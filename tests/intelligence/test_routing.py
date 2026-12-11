"""Testes da Fase 4 — Model Selector, Circuit Breaker, Quotas."""

from __future__ import annotations

from backend.contracts.models import ModelProfile
from backend.intelligence.orchestrator.circuit_breaker import CircuitBreaker, ProviderState
from backend.intelligence.orchestrator.health import HealthMonitor
from backend.intelligence.orchestrator.quotas import QuotaManager, QuotaSource
from backend.intelligence.orchestrator.selector import ModelSelector, SelectionInput


class _DummyConsumption:
    def record_usage(self, *a, **k):
        return None


def test_circuit_breaker_cooldown():
    cb = CircuitBreaker(failure_threshold=2, cooldown_seconds=0.1)
    cb.record_failure("p1", state=ProviderState.UNAVAILABLE)
    cb.record_failure("p1", state=ProviderState.UNAVAILABLE)
    assert cb.allow_request("p1") is False  # cooldown
    import time
    time.sleep(0.15)
    assert cb.allow_request("p1") is True  # half-open após cooldown
    cb.record_success("p1")
    assert cb.entry("p1").state == ProviderState.HEALTHY


def test_health_blocks_requests():
    hm = HealthMonitor()
    assert hm.snapshot("p1").state == ProviderState.HEALTHY
    hm.record_failure("p1", "fora do ar", state=ProviderState.UNAVAILABLE)
    assert hm.snapshot("p1").state.blocks_new_requests() is True


def test_quota_source_differentiated():
    qm = QuotaManager.__new__(QuotaManager)
    qm._consumption = _DummyConsumption()
    qm._provider_limits = {}
    qm.set_provider_limit("groq", requests=100, tokens=10000, source=QuotaSource.OFFICIAL)
    st = qm.status("groq")
    assert st.quota_source == QuotaSource.OFFICIAL
    assert st.limit_requests == 100


def test_selector_skips_unavailable():
    hm = HealthMonitor()
    cb = CircuitBreaker()
    qm = QuotaManager.__new__(QuotaManager)
    qm._consumption = _DummyConsumption()
    qm._provider_limits = {}
    sel = ModelSelector(hm, cb, qm)
    hm.record_failure("cloud", "indisponível", state=ProviderState.UNAVAILABLE)
    out = sel.select([("cloud", "m1"), ("local", "m2")], SelectionInput(
        request=None,
        provider_health=hm.all_snapshots(),
        circuit_states={},
        quota_status={},
    ))
    assert out.chosen_provider == "local"
    assert "cloud" in out.reason or "unavailable" in str(out.skipped)
