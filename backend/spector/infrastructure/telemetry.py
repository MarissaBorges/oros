"""Thread-safe telemetry collector for SPECTOR commercial intelligence metrics."""

from __future__ import annotations

import math
import resource
import threading
from collections import defaultdict
from typing import Any

from backend.spector.analytics import SpectorAnalytics
from backend.spector.security import redact_secrets

KNOWN_SPECTOR_METRICS: tuple[str, ...] = (
    "spector.search.duration",
    "spector.discovery.first_result_latency",
    "spector.providers.requests",
    "spector.providers.errors",
    "spector.providers.latency",
    "spector.enrichment.coverage",
    "spector.entity_resolution.conflicts",
    "spector.opportunity.false_positives",
    "spector.website_scan.duration",
    "spector.llm.tokens",
    "spector.api.quota_used",
    "spector.api.estimated_cost",
)


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = max(0, min(len(sorted_vals) - 1, math.ceil(pct * len(sorted_vals)) - 1))
    return round(sorted_vals[idx], 2)


def _process_rss_mb() -> float:
    try:
        return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0, 2)
    except Exception:
        return 0.0


class SpectorTelemetry:
    """In-memory metric aggregator with secret redaction and optional analytics span forwarding."""

    def __init__(self, *, analytics: SpectorAnalytics | None = None) -> None:
        self.analytics = analytics
        self._lock = threading.Lock()
        self._counters: dict[str, dict[str, float]] = {
            name: defaultdict(float) for name in KNOWN_SPECTOR_METRICS
        }
        self._distributions: dict[str, list[float]] = {
            name: [] for name in KNOWN_SPECTOR_METRICS
        }
        self._gauges: dict[str, float] = {}

    def _safe_tags(self, tags: dict[str, Any] | None) -> str:
        if not tags:
            return "default"
        parts = [f"{k}={redact_secrets(str(v))}" for k, v in sorted(tags.items())]
        return ",".join(parts)

    def increment(self, metric: str, value: float = 1.0, *, tags: dict[str, Any] | None = None) -> None:
        """Add a delta to a labeled counter metric."""
        label = self._safe_tags(tags)
        with self._lock:
            bucket = self._counters.setdefault(metric, defaultdict(float))
            bucket[label] += float(value)

    def record_duration(
        self,
        metric: str,
        duration_ms: float,
        *,
        tags: dict[str, Any] | None = None,
        trace_id: str | None = None,
        stage: str | None = None,
        provider: str | None = None,
    ) -> None:
        """Record a duration observation in milliseconds and optionally emit a trace span."""
        label = self._safe_tags(tags)
        val = max(0.0, float(duration_ms))
        with self._lock:
            self._distributions.setdefault(metric, []).append(val)
            self._counters.setdefault(metric, defaultdict(float))[label] += 1.0
        if self.analytics is not None and trace_id:
            try:
                self.analytics.record_span(
                    trace_id=trace_id,
                    stage=stage or metric,
                    status="ok",
                    provider=provider,
                    duration_ms=val,
                    metadata=tags,
                )
            except Exception:
                # Analytics forwarding must never break search execution
                pass

    def record_gauge(self, metric: str, value: float, *, tags: dict[str, Any] | None = None) -> None:
        """Store the latest scalar gauge value and keep distribution history."""
        label = self._safe_tags(tags)
        key = f"{metric}[{label}]" if tags else metric
        with self._lock:
            self._gauges[key] = float(value)
            self._distributions.setdefault(metric, []).append(float(value))

    def snapshot(self) -> dict[str, Any]:
        """Return redacted summary statistics across all registered SPECTOR metrics."""
        with self._lock:
            counters = {
                metric: {lbl: round(val, 4) for lbl, val in buckets.items()}
                for metric, buckets in self._counters.items()
                if buckets
            }
            distributions: dict[str, dict[str, float]] = {}
            for metric, samples in self._distributions.items():
                if not samples:
                    continue
                ordered = sorted(samples)
                distributions[metric] = {
                    "count": len(ordered),
                    "median": _percentile(ordered, 0.50),
                    "p95": _percentile(ordered, 0.95),
                    "max": round(ordered[-1], 2),
                }
            gauges = {k: round(v, 4) for k, v in self._gauges.items()}
        return {
            "metrics": list(KNOWN_SPECTOR_METRICS),
            "counters": counters,
            "distributions": distributions,
            "gauges": gauges,
            "process_rss_mb": _process_rss_mb(),
        }
