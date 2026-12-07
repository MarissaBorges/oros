"""F20 integrated end-to-end release suite covering the full Spector commercial lifecycle and restart."""

from __future__ import annotations

import json
import os
from datetime import timedelta

import django
import pytest
from django.test import Client

from backend.app.bootstrap import create_application
from backend.contracts.common import utc_now
from backend.spector import views
from backend.spector.discovery import DiscoveryCandidate, StructuredSourceConnector
from backend.spector.models import Company, Contact, Conversation, OutreachDraft
from backend.spector.policies import normalize_recipient
from backend.spector.research import ResearchSource, StructuredResearchConnector
from backend.spector.services import ServiceCatalog

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
django.setup()


def test_full_spector_lifecycle_restart_handoff_suppression_analytics_rbac_and_lgpd(
    tmp_path, monkeypatch
):
    db_path = tmp_path / "oros_e2e.sqlite3"
    log_dir = tmp_path / "logs"
    override_path = tmp_path / "override.yaml"
    override_path.write_text("spector:\n  enabled: true\n", encoding="utf-8")

    # Fixed daytime timestamps inside F17 default allowed hours (08:00-20:00)
    t_base = utc_now().replace(hour=14, minute=0, second=0, microsecond=0)
    t_reply = t_base + timedelta(minutes=2)
    t_dispatch = t_reply + timedelta(minutes=31)
    t_escalate = t_dispatch + timedelta(minutes=2)
    t_human = t_escalate + timedelta(minutes=2)
    t_optout = t_human + timedelta(minutes=2)

    app = create_application(
        db_path=db_path,
        config_override_path=override_path,
        log_dir=log_dir,
        legacy_json_path=None,
        auto_start=False,
    )
    app.start()

    try:
        assert app.migration_runner.applied_versions() == list(range(1, 19))

        # 1. Seed active service in ServiceCatalog
        catalog = ServiceCatalog(app.spector_repository)
        svc = catalog.create(
            {
                "name": "Automação de Agenda Clínica",
                "status": "active",
                "short_description": "Triagem e confirmação automatizada de consultas.",
                "full_description": "Fluxo completo de agendamento e lembretes integrados.",
                "target_market": "Clínicas médicas",
                "problems_solved": ["Agendamentos exclusivamente por telefone"],
                "benefits": ["Menos filas na recepção", "Redução de faltas"],
                "deliverables": ["Fluxo automatizado de agendamento", "Painel operacional"],
                "limitations": ["Não substitui sistema de prontuário eletrônico"],
                "objections": ["Nossa equipe é enxuta"],
                "responses_to_objections": [
                    "A implantação acompanha a rotina atual sem exigir equipe técnica."
                ],
                "pricing_model": "Assinatura mensal",
                "pricing_information": "Planos a partir de R$ 1.200/mês",
            }
        )

        # 2. Create & activate campaign
        camp = app.spector_campaigns.create_campaign(
            {
                "name": "Campanha Clínicas Sul E2E",
                "target_market": "Clínicas médicas",
                "target_region": "Curitiba",
                "status": "active",
                "service_ids": [svc.id],
            }
        )

        # 3. Discovery (deterministic offline connector)
        app.spector_discovery.register(
            StructuredSourceConnector(
                "dir_e2e",
                lambda query, limit: [
                    DiscoveryCandidate(
                        name="Clínica Horizonte E2E",
                        source_url="https://diretorio.example.org/clinica-horizonte",
                        website="https://clinicahorizonte.example.org",
                        document_number="12.345.678/0001-95",
                        city="Curitiba",
                        state="PR",
                        country="BR",
                        quality=0.9,
                    )
                ],
            )
        )
        disc_run_id = app.spector_discovery.start(
            camp.id, sources=["dir_e2e"], max_queries=1, max_candidates=5
        )
        disc_run = app.spector_discovery.execute_next(disc_run_id)
        assert disc_run["status"] == "completed"
        hits = app.spector_discovery.hits(disc_run_id)
        assert len(hits) == 1 and hits[0]["company_id"] is not None
        company_id = hits[0]["company_id"]
        discovered = app.spector_repository.get(Company, company_id)
        assert discovered is not None
        app.spector_repository.save(
            discovered.model_copy(
                update={"industry": "Clínica médica", "phone": "+55 41 99999-1234"}
            )
        )

        # Attach primary verified contact for outreach & later LGPD check
        contact = app.spector_repository.save(
            Contact(
                company_id=company_id,
                name="Dra. Helena Costa",
                role="Diretora Clínica",
                email="helena@clinicahorizonte.example.org",
                phone="+55 41 99999-1234",
                channel="whatsapp",
                profile_url="https://linkedin.example.org/in/helenacosta",
                verification_status="verified",
                consent_status="unknown",
            )
        )

        # 4. Research (2 independent structured sources)
        docs = {
            "https://clinicahorizonte.example.org/contato": {
                "title": "Contato Clínica Horizonte",
                "content": "Agendamentos exclusivamente por telefone em horário comercial.",
                "claims": [
                    {
                        "claim_type": "process_signal",
                        "value": "Agendamentos exclusivamente por telefone",
                        "excerpt": "Agendamentos exclusivamente por telefone em horário comercial.",
                        "kind": "fact",
                        "single_valued": True,
                    }
                ],
            },
            "https://guiamedico.example.org/horizonte": {
                "title": "Guia Médico PR",
                "content": "Pacientes relatam agendamentos exclusivamente por telefone e fila de espera.",
                "claims": [
                    {
                        "claim_type": "process_signal",
                        "value": "Agendamentos exclusivamente por telefone",
                        "excerpt": "Pacientes relatam agendamentos exclusivamente por telefone",
                        "kind": "fact",
                        "single_valued": True,
                    }
                ],
            },
        }
        app.spector_research.register(
            StructuredResearchConnector("dir_res", lambda url, _: docs[url])
        )
        res_run_id = app.spector_research.start(
            camp.id,
            company_id,
            sources=[ResearchSource(connector_name="dir_res", url=u) for u in docs],
            max_requests=2,
        )
        app.spector_research.execute_next(res_run_id)
        res_final = app.spector_research.execute_next(res_run_id)
        assert res_final["status"] == "completed"

        # 5. Problem Detection
        assessments = app.spector_problem_detection.detect(camp.id, company_id)
        assert len(assessments) >= 1

        # 6. Matching & Qualification
        qual = app.spector_qualification.evaluate(camp.id, company_id)
        assert qual["qualification"]["qualification_status"] == "qualified"
        assert qual["matching_status"] == "matched"

        # 7. Sales Strategy
        strat = app.spector_strategy.generate(camp.id, company_id)
        draft = app.spector_repository.get(OutreachDraft, strat["draft_id"])
        assert draft is not None and draft.sent_at is None

        # 8. Interactive Dossier (6 sections + human review approval)
        dossier_before = app.spector_dossier.get_dossier(camp.id, company_id)
        assert set(dossier_before.keys()) >= {
            "identification",
            "research",
            "diagnosis",
            "solutions",
            "qualification",
            "approach",
            "workflow",
        }
        reviewed = app.spector_dossier.approve_opportunity(
            camp.id, company_id, notes="Aprovado para envio inicial"
        )
        assert reviewed["workflow"]["state"] == "awaiting_approval"

        # 9. Bound Approval
        expected_hash = reviewed["approach"]["approval"]["content_sha256"]
        issued = app.spector_approvals.approve_draft(
            campaign_id=camp.id,
            company_id=company_id,
            draft_id=draft.id,
            recipient=contact.phone,
            channel="whatsapp",
            approved_by="borges",
            expected_content_sha256=expected_hash,
            as_of=t_base,
        )

        # 10. Outreach Dispatch through OutreachPolicyGuard + SimulatedChannelAdapter
        sent = app.spector_channels.send_initial_outreach(
            campaign_id=camp.id,
            company_id=company_id,
            draft_id=draft.id,
            approval_id=issued["approval_id"],
            approval_token=issued["token"],
            recipient=contact.phone,
            channel="whatsapp",
            idempotency_key="e2e-initial-1",
            contact_id=contact.id,
            as_of=t_base,
        )
        assert sent["status"] == "sent"
        conv_id = sent["conversation_id"]
        assert conv_id is not None

        # 11. Inbound Catalog Reply under auto_authorized
        app.spector_conversations.set_attendance_mode(conv_id, "auto_authorized")
        app.spector_channels.receive_inbound(
            "whatsapp",
            {
                "external_message_id": "e2e-in-1",
                "sender": contact.phone,
                "content": "Como funciona o fluxo automatizado de agendamento?",
            },
            as_of=t_reply,
        )
        reply_res = app.spector_conversations.process_inbound(conv_id, as_of=t_reply)
        assert reply_res["action"] == "queued_auto_reply"
        dispatched = app.spector_channels.dispatch_due(as_of=t_dispatch)
        assert len(dispatched) == 1 and dispatched[0]["status"] == "sent"

        # 12. Interest / Negotiation Escalation -> pauses automation + urgent handoff
        app.spector_channels.receive_inbound(
            "whatsapp",
            {
                "external_message_id": "e2e-in-2",
                "sender": contact.phone,
                "content": "Temos interesse, podemos negociar uma proposta?",
            },
            as_of=t_escalate,
        )
        esc_res = app.spector_conversations.process_inbound(conv_id, as_of=t_escalate)
        assert esc_res["action"] == "handoff_triggered"
        handoff_id = esc_res["handoff_id"]

        # Record trace spans + token usage before restart
        trace_id = "trc_e2e_1"
        app.spector_analytics.record_span(
            trace_id=trace_id,
            stage="outreach",
            status="completed",
            campaign_id=camp.id,
            task_id="e2e-task-1",
            company_id=company_id,
            agent_role="strategy",
            provider="local",
            model_name="qwen2.5:3b",
            duration_ms=42.0,
            as_of=t_base,
        )
        with app.spector_repository.db.transaction() as conn:
            conn.execute(
                """INSERT INTO model_usage
                   (request_id, period, provider, model, module, campaign_id, task_id, agent_id,
                    input_tokens, output_tokens, cached_input_tokens, reserved_usd, calculated_usd, status, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    "req_e2e_1",
                    "2026-12",
                    "local",
                    "qwen2.5:3b",
                    "spector",
                    camp.id,
                    "e2e-task-1",
                    "strategy",
                    300,
                    90,
                    0,
                    0.0,
                    0.0,
                    "settled",
                    t_base.isoformat(),
                ),
            )

        # Issue operator tokens before restart to verify credential persistence too
        _, tok_viewer = app.spector_security.issue_token(
            label="e2e-viewer", role="viewer", created_by="root"
        )
        _, tok_admin = app.spector_security.issue_token(
            label="e2e-admin", role="admin", created_by="root"
        )
    finally:
        app.stop()

    # 13. Full application restart against the same SQLite DB & override config
    app2 = create_application(
        db_path=db_path,
        config_override_path=override_path,
        log_dir=log_dir,
        legacy_json_path=None,
        auto_start=False,
    )
    app2.start()

    try:
        assert app2.spector_campaigns.get_campaign(camp.id)["status"] == "active"
        assert app2.spector_conversations.get_control(conv_id)["automation_paused"] == 1
        assert len(app2.spector_handoff.list_handoffs(status="pending", campaign_id=camp.id)) == 1
        assert len(app2.spector_analytics.trace_timeline(trace_id)) == 1

        # 14. Human Takeover + Human Reply + Resolve
        accepted = app2.spector_handoff.accept_handoff(handoff_id, assigned_to="borges")
        assert accepted["status"] == "accepted"
        human_msg = app2.spector_conversations.send_human_message(
            conv_id,
            content="Olá Dra. Helena, sou o Borges e assumo o atendimento por aqui.",
            sender="borges",
            idempotency_key="e2e-human-1",
            as_of=t_human,
        )
        assert human_msg["status"] == "sent"
        resolved = app2.spector_handoff.resolve_handoff(
            handoff_id, resolved_by="borges", resume_mode="auto_authorized"
        )
        assert resolved["status"] == "resolved"
        assert app2.spector_conversations.get_control(conv_id)["automation_paused"] == 0

        # 15. Opt-out Global Suppression blocks future outreach across campaigns
        app2.spector_channels.receive_inbound(
            "whatsapp",
            {
                "external_message_id": "e2e-in-3",
                "sender": contact.phone,
                "content": "Por favor pare de me mandar mensagens, nao quero receber mais contato.",
            },
            as_of=t_optout,
        )
        opt_res = app2.spector_conversations.process_inbound(conv_id, as_of=t_optout)
        assert opt_res["action"] == "suppressed_opt_out"
        assert app2.spector_policies.is_suppressed(contact.phone) is True

        camp2 = app2.spector_campaigns.create_campaign({"name": "Campanha Bloqueio", "status": "active"})
        gate = app2.spector_policies.check_send_allowed(
            camp2.id,
            contact.phone,
            "whatsapp",
            message_kind="initial_outreach",
            as_of=t_optout + timedelta(minutes=5),
        )
        assert gate.allowed is False and "suppress" in gate.reason.lower()

        # 16. Analytics + HTTP RBAC + LGPD Erasure preserving suppression
        metrics = app2.spector_analytics.campaign_metrics(camp.id)
        assert metrics["companies_discovered"] >= 1
        assert metrics["companies_qualified"] >= 1
        assert metrics["messages_sent"] == 3
        assert metrics["replies_received"] == 3
        assert metrics["human_handoffs"] == 1
        assert metrics["opt_outs_suppressed"] == 1
        assert metrics["tokens_and_costs"]["total_tokens"] == 390
        assert metrics["execution"]["span_count"] == 1

        monkeypatch.setattr(views, "get_application", lambda: app2)
        monkeypatch.setattr(views, "_enabled", lambda: True)

        c_view = Client(HTTP_HOST="localhost", HTTP_AUTHORIZATION=f"Bearer {tok_viewer}")
        assert c_view.get(f"/api/spector/campaigns/{camp.id}/metrics").status_code == 200
        assert c_view.get(f"/api/spector/traces/{trace_id}").status_code == 200
        assert (
            c_view.post("/api/spector/campaigns", data='{"name":"X"}', content_type="application/json").status_code
            == 403
        )

        c_adm = Client(HTTP_HOST="localhost", HTTP_AUTHORIZATION=f"Bearer {tok_admin}")
        erased_res = c_adm.post(
            f"/api/spector/contacts/{contact.id}/erase",
            data=json.dumps({"reason": "e2e_lgpd_verification"}),
            content_type="application/json",
        )
        assert erased_res.status_code == 200
        erased_body = erased_res.json()
        assert erased_body["suppression_preserved"] == 1

        erased_contact = app2.spector_repository.get(Contact, contact.id)
        assert erased_contact.name == f"[ERASED {contact.id}]"
        assert erased_contact.email is None
        assert erased_contact.phone is None
        assert erased_contact.consent_status == "withdrawn"
        assert app2.spector_policies.is_suppressed("+55 41 99999-1234") is True
        assert normalize_recipient("+55 41 99999-1234") in erased_body["preserved_suppression_keys"]
    finally:
        app2.stop()
