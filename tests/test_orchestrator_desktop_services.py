"""Desktop actions report observed results instead of model promises."""

from backend import orchestrator


def test_dunst_restart_reports_verified_result(monkeypatch):
    calls = []
    monkeypatch.setattr(orchestrator, "restart_dunst", lambda: calls.append(True) or {
        "ok": True, "running": True, "method": "systemd --user", "pids": ["123"],
    })
    result = orchestrator.run_orchestrator("Eu quero que você reinicie o DUST.", voice_mode=True)
    assert calls == [True]
    assert result["answer"] == "Reiniciei o Dunst e confirmei que o processo está rodando."
    assert result["tools_used"][0]["ok"] is True


def test_dunst_failure_reports_error_without_claiming_success(monkeypatch):
    monkeypatch.setattr(orchestrator, "restart_dunst", lambda: {
        "ok": False, "running": False, "error": "Falha ao conectar ao barramento do usuário.",
    })
    result = orchestrator.run_orchestrator("Renécie o dust.", voice_mode=True)
    assert "Não consegui reiniciar" in result["answer"]
    assert "barramento" in result["answer"]
    assert result["tools_used"][0]["ok"] is False


def test_dunst_status_does_not_promise_restart(monkeypatch):
    monkeypatch.setattr(orchestrator, "dunst_status", lambda: {
        "ok": True, "running": False, "pids": [],
    })
    result = orchestrator.run_orchestrator("Verifique o status do DUST.", voice_mode=True)
    assert result["answer"] == "Dunst não está rodando. Não executei nenhum reinício nesta verificação."


def test_unexecuted_service_action_cannot_be_reported_as_done():
    question = "Eu quero que você reinicie o serviço."
    claimed = "Reiniciando agora."
    assert "Não executei" in orchestrator._enforce_service_action_evidence(question, claimed, [])
    failure = [{"name": "run_shell", "ok": False, "error": "permissão negada"}]
    assert "permissão negada" in orchestrator._enforce_service_action_evidence(question, claimed, failure)
