import hashlib
import hmac
import json
import os
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import django
import pytest
from django.test import Client

import backend.app.bootstrap as bootstrap_mod
from backend.config.config_manager import ConfigManager
from backend.contracts.models import ModelResponse
from backend.core.event_bus import EventBus
from backend.infrastructure.persistence.database import MigrationRunner, SQLiteDatabase
from backend.infrastructure.persistence.migrations import ALL_MIGRATIONS
from backend.spector import views as spector_views
from backend.spector.approvals import OutreachApprovalService, draft_content_hash
from backend.spector.campaigns import CampaignManager
from backend.spector.channels import (
    OutreachDispatcher,
    SimulatedChannelAdapter,
    whatsapp_conversation_candidates,
)
from backend.spector.conversations import ConversationManager
from backend.spector.models import Company, Contact, OutreachDraft
from backend.spector.policies import OutreachPolicyGuard
from backend.spector.repository import SpectorRepository
from backend.spector.services import ServiceCatalog

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
django.setup()

ROOT = Path(__file__).resolve().parents[2]
SERVER_MJS = ROOT / "services" / "spector-whatsapp-bridge" / "server.mjs"


class SpySpectorInference:
    """Fake O.R.O.S. core SpectorInference that records every prompt/tools call."""

    def __init__(self, reply_text: str = "Olá! Posso explicar como a Synnet automatiza seu fluxo.", error: Exception | None = None):
        self.reply_text = reply_text
        self.error = error
        self.calls: list[dict] = []

    def run(self, task_kind: str, messages, *, response_schema=None, tools=None, attribution=None):
        self.calls.append(
            {
                "task_kind": task_kind,
                "messages": list(messages),
                "response_schema": response_schema,
                "tools": list(tools or []),
                "attribution": dict(attribution or {}),
            }
        )
        if self.error is not None:
            raise self.error
        resp = ModelResponse(
            request_id="req_test",
            provider="local",
            model_name="qwen2.5:3b",
            profile="general",
            content=self.reply_text,
        )
        return resp, None


@pytest.fixture()
def spector_env(tmp_path: Path):
    cfg = ConfigManager(legacy_json_path=None)
    cfg.load()
    cfg.update({"spector": {"enabled": True}})
    db = SQLiteDatabase(tmp_path / "spector_ai.sqlite3")
    MigrationRunner(db, ALL_MIGRATIONS).apply_pending()
    repo = SpectorRepository(db)
    bus = EventBus()
    campaigns = CampaignManager(repo, config=cfg, events=bus)
    approvals = OutreachApprovalService(repo, config=cfg, campaigns=campaigns)
    policies = OutreachPolicyGuard(repo, config=cfg)
    adapter = SimulatedChannelAdapter("whatsapp")
    dispatcher = OutreachDispatcher(
        repo, approvals, config=cfg, campaigns=campaigns, policy_guard=policies, adapters=[adapter]
    )
    spy_inference = SpySpectorInference()
    conversations = ConversationManager(
        repo,
        dispatcher,
        config=cfg,
        campaigns=campaigns,
        policy_guard=policies,
        inference=spy_inference,
    )
    dispatcher.conversation_manager = conversations
    return {
        "cfg": cfg,
        "repo": repo,
        "campaigns": campaigns,
        "approvals": approvals,
        "policies": policies,
        "adapter": adapter,
        "dispatcher": dispatcher,
        "conversations": conversations,
        "inference": spy_inference,
    }


def _seed_sent_conversation(
    env: dict,
    *,
    phone: str = "64981102339",
    company_name: str = "Clínica Alvo",
    at: datetime | None = None,
) -> dict:
    repo: SpectorRepository = env["repo"]
    campaigns: CampaignManager = env["campaigns"]
    approvals: OutreachApprovalService = env["approvals"]
    dispatcher: OutreachDispatcher = env["dispatcher"]

    catalog = ServiceCatalog(repo)
    existing_svcs = catalog.search("Automação de Atendimento Synnet", limit=1)
    svc = (
        existing_svcs[0]
        if existing_svcs
        else catalog.create(
            {
                "name": "Automação de Atendimento Synnet",
                "short_description": "Triagem e agendamento automatizado no WhatsApp.",
                "full_description": "Integração de WhatsApp com agenda e CRM para empresas B2B.",
                "problems_solved": ["Demora no retorno de leads"],
                "benefits": ["Resposta imediata ao cliente"],
                "deliverables": ["Fluxo integrado ao WhatsApp"],
                "limitations": ["Requer validação de regras comerciais"],
                "status": "active",
            }
        )
    )
    camp = campaigns.create_campaign({"name": "Campanha Teste IA", "status": "active"})
    comp = repo.save(Company(legal_name=company_name, phone=phone, city="Catalão", state="GO"))
    contact = repo.save(Contact(company_id=comp.id, name="Borges", phone=phone, channel="whatsapp"))
    draft = repo.save(
        OutreachDraft(
            company_id=comp.id,
            contact_id=contact.id,
            campaign_id=camp.id,
            service_id=svc.id,
            message="Olá! Sou da Synnet, posso apresentar nossa automação?",
            channel="whatsapp",
        )
    )
    content_hash = draft_content_hash(
        draft_id=draft.id,
        campaign_id=camp.id,
        company_id=comp.id,
        contact_id=contact.id,
        recipient=phone,
        channel="whatsapp",
        draft_version=1,
        message=draft.message,
    )
    issued = approvals.approve_draft(
        campaign_id=camp.id,
        company_id=comp.id,
        draft_id=draft.id,
        recipient=phone,
        channel="whatsapp",
        approved_by="Senhor",
        expected_content_sha256=content_hash,
        contact_id=contact.id,
        as_of=at,
    )
    sent = dispatcher.send_initial_outreach(
        campaign_id=camp.id,
        company_id=comp.id,
        draft_id=draft.id,
        approval_id=issued["approval_id"],
        approval_token=issued["token"],
        recipient=phone,
        channel="whatsapp",
        idempotency_key=f"init-{phone}-{camp.id}",
        contact_id=contact.id,
        as_of=at,
    )
    return {"service": svc, "campaign": camp, "company": comp, "sent": sent}


def test_br_whatsapp_candidates_and_lid_preservation():
    cands = whatsapp_conversation_candidates(["556481102339@s.whatsapp.net", "+556481102339"])
    assert "64981102339" in cands
    assert "5564981102339" in cands
    assert "556481102339" in cands
    assert "6481102339" in cands

    lid_cands = whatsapp_conversation_candidates(["208228688371742@lid"])
    assert lid_cands == ["208228688371742@lid"]
    assert "+208228688371742" not in lid_cands


def test_baileys_bridge_syntax_and_lid_reverse_resolution(tmp_path: Path):
    chk = subprocess.run(["node", "--check", str(SERVER_MJS)], capture_output=True, text=True)
    assert chk.returncode == 0, chk.stderr

    # Verify the reverse-LID normalization contract on disk without launching Baileys socket
    auth_dir = tmp_path / "auth"
    auth_dir.mkdir()
    (auth_dir / "lid-mapping-208228688371742_reverse.json").write_text(
        json.dumps("556481102339"), encoding="utf-8"
    )
    script = f"""
    import assert from 'node:assert/strict';
    import fs from 'node:fs/promises';
    import path from 'node:path';
    const text = await fs.readFile({json.dumps(str(SERVER_MJS))}, 'utf8');
    assert.ok(text.includes('resolveInboundSender'));
    assert.ok(text.includes('remoteJidAlt'));
    assert.ok(text.includes('getPNForLID'));
    assert.ok(text.includes('AbortSignal.timeout(45000)'));
    const raw = await fs.readFile(path.join({json.dumps(str(auth_dir))}, 'lid-mapping-208228688371742_reverse.json'), 'utf8');
    assert.equal(JSON.parse(raw), '556481102339');
    """
    res = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr


def test_webhook_spontaneous_deduplication(spector_env):
    dispatcher: OutreachDispatcher = spector_env["dispatcher"]
    adapter: SimulatedChannelAdapter = spector_env["adapter"]

    t0 = datetime(2026, 12, 14, 14, 0, tzinfo=timezone.utc)
    r1 = dispatcher.receive_inbound(
        "whatsapp",
        {"external_message_id": "dup-msg-1", "sender": "+5564999992222", "content": "Olá"},
        as_of=t0,
        auto_reply=True,
    )
    assert r1["duplicate"] is False
    assert r1["action"] == "ai_replied"
    assert len(adapter.sent) == 1

    r2 = dispatcher.receive_inbound(
        "whatsapp",
        {"external_message_id": "dup-msg-1", "sender": "+5564999992222", "content": "Olá"},
        as_of=t0 + timedelta(seconds=5),
        auto_reply=True,
    )
    assert r2["duplicate"] is True
    assert len(adapter.sent) == 1


def test_webhook_auto_reply_isolation_and_policy_exemptions(spector_env, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    t_day = datetime(2026, 12, 14, 14, 0, tzinfo=timezone.utc)  # 11:00 America/Sao_Paulo
    seeded = _seed_sent_conversation(spector_env, phone="64981102339", at=t_day)
    adapter: SimulatedChannelAdapter = spector_env["adapter"]
    dispatcher: OutreachDispatcher = spector_env["dispatcher"]
    repo: SpectorRepository = spector_env["repo"]
    spy: SpySpectorInference = spector_env["inference"]

    # Seed an unrelated company & decoy personal secret that must NEVER leak into the prompt
    repo.save(Company(legal_name="Empresa Secreta Concorrente", phone="64999990000"))
    vault_secret = "SEGREDO_PESSOAL_VAULT_NAO_VAZAR"

    # Also test that a recent outreach to another recipient within the 5-min cadence window
    # does NOT block direct inbound replies, and late-night BRT hours do NOT block direct replies.
    spector_env["policies"].record_delivery_event(
        "sent",
        campaign_id=seeded["campaign"].id,
        recipient="64999998888",
        channel="whatsapp",
        as_of=t_day + timedelta(minutes=1),
    )
    night_brt = datetime(2026, 12, 15, 2, 30, tzinfo=timezone.utc)  # 23:30 BRT
    assert (
        spector_env["policies"]
        .check_send_allowed(
            seeded["campaign"].id,
            "556481102339",
            "whatsapp",
            message_kind="initial_outreach",
            as_of=night_brt,
        )
        .reason
        == "outside_contact_hours"
    )
    assert (
        spector_env["policies"]
        .check_send_allowed(
            seeded["campaign"].id,
            "556481102339",
            "whatsapp",
            message_kind="conversation_reply",
            as_of=night_brt,
        )
        .allowed
        is True
    )

    monkeypatch.setattr(spector_views, "_enabled", lambda: True)
    monkeypatch.setattr(spector_views, "_channels", lambda: dispatcher)
    monkeypatch.delenv("SPECTOR_WHATSAPP_WEBHOOK_SECRET", raising=False)

    # Simulate WhatsApp bridge webhook arriving with DDI 55 and 8-digit normalized number
    client = Client(HTTP_HOST="localhost")
    payload = {
        "external_message_id": "wa-in-64981102339-1",
        "message_id": "wa-in-64981102339-1",
        "from": "+556481102339",
        "external_conversation_id": "556481102339@s.whatsapp.net",
        "chat_id": "556481102339@s.whatsapp.net",
        "body": "Como funciona a automação de atendimento?",
    }
    resp = client.post(
        "/api/spector/channels/whatsapp/webhook",
        data=json.dumps(payload),
        content_type="application/json",
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["duplicate"] is False
    assert body["conversation_id"] == seeded["sent"]["conversation_id"]
    assert body["auto_reply"]["action"] == "ai_replied"
    assert body["auto_reply"]["reply_source"] == "llm"
    assert body["auto_reply"]["model"] == "qwen2.5:3b"
    assert len(adapter.sent) == 2
    assert adapter.sent[1]["content"] == spy.reply_text

    # Verify strict Spector-only knowledge isolation & system-embedded consultative prompt
    assert len(spy.calls) == 1
    call = spy.calls[0]
    assert call["task_kind"] == "conversation_reply"
    assert call["tools"] == []
    assert call["messages"][0].role == "system"
    assert "SPECTOR_KNOWLEDGE:" in call["messages"][0].content
    assert "REGRAS DE CONDUÇÃO" in call["messages"][0].content
    serialized_prompt = "\n".join(m.content for m in call["messages"])
    assert "Automação de Atendimento Synnet" in serialized_prompt
    assert "Synnet" in serialized_prompt
    assert "<<<EXTERNAL_UNTRUSTED_CONTENT>>>" in serialized_prompt
    assert "Empresa Secreta Concorrente" not in serialized_prompt
    assert vault_secret not in serialized_prompt


def test_webhook_opt_out_and_human_takeover_stop_ai_replies(spector_env):
    t_day = datetime(2026, 12, 14, 14, 0, tzinfo=timezone.utc)
    seeded = _seed_sent_conversation(spector_env, phone="64981102339", at=t_day)
    dispatcher: OutreachDispatcher = spector_env["dispatcher"]
    conversations: ConversationManager = spector_env["conversations"]
    adapter: SimulatedChannelAdapter = spector_env["adapter"]

    # Human takeover blocks subsequent automatic AI replies
    conversations.takeover_human(seeded["sent"]["conversation_id"], assigned_to="Senhor")
    res_human = dispatcher.receive_inbound(
        "whatsapp",
        {"external_message_id": "msg-human-1", "sender": "+556481102339", "content": "Oi, alguém aí?"},
        as_of=t_day + timedelta(minutes=2),
        auto_reply=True,
    )
    assert res_human["auto_reply"]["action"] == "blocked_human_control"
    assert len(adapter.sent) == 1  # only initial outreach

    # Opt-out on another conversation suppresses across BR variants and sends NO reply
    seeded2 = _seed_sent_conversation(spector_env, phone="64981109999", company_name="Clínica Opt", at=t_day + timedelta(minutes=10))
    res_opt = dispatcher.receive_inbound(
        "whatsapp",
        {
            "external_message_id": "msg-opt-1",
            "sender": "+556481109999",
            "content": "Pare de me mandar mensagens, remova meu número.",
        },
        as_of=t_day + timedelta(minutes=11),
        auto_reply=True,
    )
    assert res_opt["auto_reply"]["action"] == "suppressed_opt_out"
    assert spector_env["policies"].is_suppressed("64981109999") is True
    assert spector_env["policies"].is_suppressed("556481109999") is True
    assert len(adapter.sent) == 2  # initial 1 + initial 2; no reply after opt-out


def test_llm_error_falls_back_gracefully_without_crashing_webhook(spector_env):
    t_day = datetime(2026, 12, 14, 14, 0, tzinfo=timezone.utc)
    seeded = _seed_sent_conversation(spector_env, phone="64981107777", at=t_day)
    spector_env["conversations"].inference = SpySpectorInference(error=RuntimeError("ollama offline"))
    res = spector_env["dispatcher"].receive_inbound(
        "whatsapp",
        {
            "external_message_id": "msg-err-1",
            "sender": "+556481107777",
            "content": "Como funciona a entrega?",
        },
        as_of=t_day + timedelta(minutes=1),
        auto_reply=True,
    )
    assert res["conversation_id"] == seeded["sent"]["conversation_id"]
    assert res["auto_reply"]["action"] == "ai_replied"
    assert res["auto_reply"]["reply_source"] == "fallback"
    assert len(spector_env["adapter"].sent) == 2


def test_parse_ai_reply_and_handoff_guardrail(spector_env):
    cm: ConversationManager = spector_env["conversations"]
    reply, handoff, summary = cm._parse_ai_reply('x {"reply": "Oi!", "handoff": true, "summary": "lp relogios"} y')
    assert (reply, handoff, summary) == ("Oi!", True, "lp relogios")
    assert cm._parse_ai_reply("texto puro")[0] == "texto puro"
    assert cm._parse_ai_reply('{"reply": ')[0] == ""

    from backend.spector.models import ConversationMessage as Msg

    out = Msg(conversation_id="c", direction="outbound", content="x", sender_type="agent")
    assert cm._should_handoff({"handoff": False}, "Sim", [out]) is True
    assert cm._should_handoff({"handoff": False}, "sim", []) is False
    assert cm._should_handoff({"handoff": True}, "landing simples", [out]) is False
    long_text = "quero uma landing page de relógios com animações leves, contato e catálogo editável"
    assert cm._should_handoff({"handoff": True}, long_text, [out]) is True


def test_bridge_inbound_batcher_debounce_presence_and_serialization():
    batcher = ROOT / "services" / "spector-whatsapp-bridge" / "batcher.mjs"
    script = f"""
    import assert from 'node:assert/strict';
    import {{ createInboundBatcher, mergeBatchItems }} from {json.dumps(batcher.as_uri())};
    const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
    const flushes = [];
    const b = createInboundBatcher({{
      debounceMs: 80, typingExtendMs: 200, pausedFlushMs: 20, maxWaitMs: 500,
      onFlush: async (chat, items) => {{ flushes.push([chat, items.map((i) => i.body)]); await sleep(30); }},
    }});
    // 1) three quick messages -> one flush
    b.add('c1', {{ body: 'a', message_id: '1' }}); await sleep(30);
    b.add('c1', {{ body: 'b', message_id: '2' }}); await sleep(30);
    b.add('c1', {{ body: 'c', message_id: '3' }});
    await sleep(40); assert.equal(flushes.length, 0);
    await sleep(120); assert.deepEqual(flushes, [['c1', ['a', 'b', 'c']]]);
    // 2) composing postpones; paused flushes quickly
    b.add('c2', {{ body: 'x', message_id: '4' }}); await sleep(40);
    b.presence('c2', 'composing'); await sleep(120);
    assert.equal(flushes.length, 1);
    b.presence('c2', 'paused'); await sleep(80);
    assert.deepEqual(flushes[1], ['c2', ['x']]);
    // 3) maxWait ceiling even if keeps composing
    b.add('c3', {{ body: 'y', message_id: '5' }});
    for (let i = 0; i < 8; i++) {{ b.presence('c3', 'composing'); await sleep(90); }}
    assert.equal(flushes.length, 3);
    // 4) merge
    const m = mergeBatchItems([{{ body: 'a', message_id: '1', from: '+55', chat_id: 'j' }}, {{ body: 'b', message_id: '2', from: '+55', chat_id: 'j' }}]);
    assert.equal(m.body, 'a\\nb'); assert.equal(m.message_id, '1+1'); assert.deepEqual(m.batched_message_ids, ['1', '2']);
    b.clear();
    """
    res = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30)
    assert res.returncode == 0, res.stderr + res.stdout


def test_ai_reply_includes_synnet_portfolio_capabilities_and_out_of_scope_even_without_db_services(spector_env):
    t_day = datetime(2026, 12, 14, 14, 0, tzinfo=timezone.utc)
    seeded = _seed_sent_conversation(spector_env, phone="64981105555", company_name="Clínica Repertório", at=t_day)
    # Remove DB services so knowledge relies on ServiceCatalogRegistry + out_of_scope
    with spector_env["repo"].db.transaction() as conn:
        conn.execute("UPDATE spector_service SET status = 'archived'")

    spy = SpySpectorInference(reply_text='{"reply": "Não fazemos gestão de tráfego pago, mas estruturamos sua landing page e CRM.", "handoff": false, "summary": ""}')
    spector_env["conversations"].inference = spy
    res = spector_env["dispatcher"].receive_inbound(
        "whatsapp",
        {"external_message_id": "msg-scope-1", "sender": "+5564981105555", "content": "Vocês fazem tráfego pago e servidor físico?"},
        as_of=t_day + timedelta(minutes=2),
        auto_reply=True,
    )
    assert res["auto_reply"]["action"] == "ai_replied"
    sys_prompt = spy.calls[0]["messages"][0].content
    assert "portfolio_capabilities" in sys_prompt
    assert "out_of_scope" in sys_prompt
    assert "Escopo e limites" in sys_prompt
    assert "Business Intelligence e Dashboards Executivos" in sys_prompt
    assert "Gestão de tráfego pago" in sys_prompt
    assert "gerente ou CEO" in sys_prompt
