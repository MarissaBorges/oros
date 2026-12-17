import json
import sqlite3

from django.test import Client

from backend.research_runtime import chat_bridge
from backend.research_runtime.runtime import ExtractedSource, ResearchSession
from backend.orchestrator import ResearchDocumentsTool


def test_research_documents_persist_and_followup_retrieves_relevant_passage(tmp_path):
    path = tmp_path / "chat.sqlite3"
    db = sqlite3.connect(path)
    session = ResearchSession(id="research-1", query="energia solar", status="completed", semantics="success")
    session.sources = [
        ExtractedSource(url="https://example.org/solar", title="Solar cells", snippet="",
                        text="Solar cells use photovoltaic conversion to generate electricity.", source="openalex"),
        ExtractedSource(url="https://example.org/wind", title="Wind turbines", snippet="",
                        text="Wind turbines use moving air to generate electricity.", source="crossref"),
    ]
    chat_bridge.save_session(db, session)
    assert chat_bridge.attach_session(db, 7, session.id)
    db.close()
    reopened = sqlite3.connect(path)
    results = chat_bridge.retrieve(reopened, 7, "photovoltaic solar conversion")
    assert results[0]["url"] == "https://example.org/solar"
    assert "photovoltaic" in results[0]["excerpt"]
    assert chat_bridge.session_ids(reopened, 8) == []
    reopened.close()


def test_short_followup_stays_on_research_topic(tmp_path):
    db = sqlite3.connect(tmp_path / "chat.sqlite3")
    session = ResearchSession(id="topic-1", query="perovskite solar cell efficiency",
                              status="completed", semantics="success")
    session.sources = [
        ExtractedSource(url="https://example.org/heat", title="Heat pump efficiency", snippet="",
                        text="A study of heat pump efficiency.", source="crossref"),
        ExtractedSource(url="https://example.org/solar", title="Perovskite solar cell efficiency", snippet="",
                        text="A study of solar cell conversion efficiency.", source="openalex"),
    ]
    chat_bridge.save_session(db, session)
    chat_bridge.attach_session(db, 1, session.id)
    assert chat_bridge.retrieve(db, 1, "Qual estudo fala de eficiência?")[0]["url"] == "https://example.org/solar"
    db.close()


def test_followup_does_not_trigger_new_research():
    assert chat_bridge.wants_new_research("Pesquise artigos sobre energia solar")
    assert chat_bridge.wants_new_research("Busque estudos recentes")
    assert chat_bridge.wants_new_research("OROS, pode pesquisar novos estudos sobre isso?")
    assert not chat_bridge.wants_new_research("Resuma os métodos desta pesquisa")
    assert not chat_bridge.wants_new_research("Qual dos artigos tem a melhor evidência?")


def test_agent_can_query_attached_research_documents():
    tool = ResearchDocumentsTool(lambda query: [{"title": "Paper", "url": "https://example.org/paper",
                                                 "excerpt": f"Resultado de {query}"}])
    result = tool.execute(query="método")
    assert result.success
    assert "https://example.org/paper" in result.content
    assert "método" in result.content


def test_research_attaches_and_chat_stream_retrieves_references(tmp_path, monkeypatch):
    from backend import views

    monkeypatch.setattr(views, "CHAT_DB", tmp_path / "chat.sqlite3")
    client = Client()
    created = client.post("/api/chat/history", data=json.dumps({"title": "Pesquisa solar"}),
                          content_type="application/json").json()
    cid = created["conversation_id"]
    session = ResearchSession(id="session-1", query="solar", status="completed", semantics="success")
    session.sources = [ExtractedSource(url="https://api.openalex.org/works/W123", title="Solar paper",
                                      snippet="Photovoltaic cell efficiency improved.",
                                      text="Photovoltaic cell efficiency improved in the experiment.", source="openalex")]
    views._save_research_session(session)
    attached = client.post("/api/research/attach", data=json.dumps({
        "conversation_id": cid, "session_id": session.id}), content_type="application/json")
    assert attached.status_code == 200

    def fake_orchestrator(question, **kwargs):
        assert kwargs["research_sources"][0]["url"] == "https://api.openalex.org/works/W123"
        assert kwargs["research_sources"][0]["excerpt"]
        return {"answer": "O estudo relatou melhora de eficiência.", "sources": [
            {"title": kwargs["research_sources"][0]["title"],
             "url": kwargs["research_sources"][0]["url"]}]}

    monkeypatch.setattr(views, "run_orchestrator", fake_orchestrator)
    response = client.post("/api/chat/stream", data=json.dumps({
        "message": "Resuma a eficiência do estudo", "conversation_id": cid}),
        content_type="application/json")
    events = [json.loads(part.removeprefix("data: ")) for chunk in response.streaming_content
              for part in chunk.decode().split("\n\n") if part]
    assert events[-1]["type"] == "done"
    assert events[-1]["sources"][0]["url"] == "https://api.openalex.org/works/W123"
    history = client.get(f"/api/chat/history/{cid}").json()
    assert history["messages"][-1]["payload"]["sources"][0]["title"] == "Solar paper"


def test_research_attach_creates_chat_only_for_usable_session(tmp_path, monkeypatch):
    from backend import views

    monkeypatch.setattr(views, "CHAT_DB", tmp_path / "chat.sqlite3")
    client = Client()
    unavailable = ResearchSession(id="empty-1", query="sem fontes", status="completed", semantics="unavailable")
    views._save_research_session(unavailable)
    rejected = client.post("/api/research/attach", data=json.dumps({"session_id": unavailable.id}),
                           content_type="application/json")
    assert rejected.status_code == 409
    assert client.get("/api/chat/history").json()["conversations"] == []

    session = ResearchSession(id="usable-1", query="energia solar", status="completed", semantics="success")
    session.sources = [ExtractedSource(url="https://example.org/solar", title="Solar", snippet="Energia solar",
                                       text="Estudo sobre energia solar.", source="openalex")]
    views._save_research_session(session)
    attached = client.post("/api/research/attach", data=json.dumps({"session_id": session.id}),
                           content_type="application/json")
    assert attached.status_code == 200
    cid = attached.json()["conversation_id"]
    with sqlite3.connect(views.CHAT_DB) as conn:
        assert chat_bridge.session_ids(conn, cid) == [session.id]


def test_explicit_chat_research_creates_persistent_conversation(tmp_path, monkeypatch):
    from backend import views

    monkeypatch.setattr(views, "CHAT_DB", tmp_path / "chat.sqlite3")
    session = ResearchSession(id="live-1", query="solar", status="completed", semantics="success")
    session.sources = [ExtractedSource(url="https://example.org/solar", title="Solar study",
                                      snippet="Solar efficiency", text="Solar efficiency increased.",
                                      source="openalex")]

    class Runtime:
        def start(self, query):
            return session.id

        def execute(self, session_id):
            return session

    monkeypatch.setattr(views, "_get_research_runtime", lambda: Runtime())

    def answer(question, **kwargs):
        assert kwargs["research_sources"][0]["url"] == session.sources[0].url
        return {"answer": "Estudo encontrado.", "sources": [{"title": "Solar study", "url": session.sources[0].url}]}

    monkeypatch.setattr(views, "run_orchestrator", answer)
    client = Client()
    result = client.post("/api/chat", data=json.dumps({"message": "Pesquise energia solar"}),
                         content_type="application/json").json()
    assert result["research_semantics"] == "success"
    assert result["research_session_ids"] == [session.id]
    assert len(client.get(f"/api/chat/history/{result['conversation_id']}").json()["messages"]) == 2


def test_research_attach_hydrates_missing_session_from_payload(tmp_path, monkeypatch):
    from backend import views

    monkeypatch.setattr(views, "CHAT_DB", tmp_path / "chat.sqlite3")
    client = Client()

    missing = client.post(
        "/api/research/attach",
        data=json.dumps({"session_id": "missing-no-sources"}),
        content_type="application/json",
    )
    assert missing.status_code == 404

    hydrated = client.post(
        "/api/research/attach",
        data=json.dumps({
            "session_id": "hydrated-1",
            "query": "Computação quântica",
            "semantics": "success",
            "sources": [
                {
                    "title": "Artigo Qubit",
                    "url": "https://example.org/qubit",
                    "source": "openalex",
                    "snippet": "Correção de erros quânticos.",
                    "text": "Correção de erros quânticos reduz decoerência em qubits supercondutores.",
                }
            ],
        }),
        content_type="application/json",
    )
    assert hydrated.status_code == 200, hydrated.content
    cid = hydrated.json()["conversation_id"]
    with sqlite3.connect(views.CHAT_DB) as conn:
        assert chat_bridge.session_ids(conn, cid) == ["hydrated-1"]
        retrieved = chat_bridge.retrieve(conn, cid, "decoerência qubits")
    assert retrieved and retrieved[0]["url"] == "https://example.org/qubit"
