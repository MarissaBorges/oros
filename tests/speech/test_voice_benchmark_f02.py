"""Tests validating F02 benchmark artifact, memory budget calculations, and model selection."""

from __future__ import annotations

import json
from pathlib import Path

from tests.benchmarks.benchmark_voice_models_f02 import compute_joint_memory_budgets

ROOT = Path(__file__).resolve().parent.parent.parent


def test_f02_benchmark_artifact_contains_real_isolated_measurements() -> None:
    artifact = ROOT / "docs" / "voice" / "benchmarks" / "f02_benchmark_results.json"
    assert artifact.is_file()
    data = json.loads(artifact.read_text(encoding="utf-8"))

    assert data["benchmark_version"] == "f02_v1"
    assert data["environment"]["gpu"]["compute_cap"] == "7.5"
    asr_models = {row["model"]: row for row in data["asr_results"]}
    assert {"base", "small"} <= set(asr_models)
    assert asr_models["small"]["streaming_mode"] == "windowed_incremental"
    assert asr_models["small"]["pt_avg_wer"] < asr_models["base"]["pt_avg_wer"]
    assert asr_models["small"]["rss_delta_mb"] > 0

    tts_models = {row["model"]: row for row in data["tts_results"]}
    assert {"pt_BR-cadu-medium", "pt_BR-faber-medium", "pt_BR-jeff-medium"} <= set(tts_models)
    for row in tts_models.values():
        assert row["ttfa_first_chunk_ms"] > 0
        assert row["vram_delta_mb"] == 0
        assert row["offline_capable"] is True

    budgets = data["joint_memory_budgets"]
    assert budgets["profile_a_local"]["fits_vram_budget"] is True
    assert budgets["profile_b_hybrid"]["joint_vram_mb"] == 0


def test_joint_memory_budget_calculator_guards_4gb_vram() -> None:
    budgets = compute_joint_memory_budgets(
        [{"model": "small", "vram_delta_mb": 0, "rss_delta_mb": 1180.0}],
        [{"model": "pt_BR-cadu-medium", "rss_delta_mb": 165.0}],
        free_vram_mb=3673,
        max_vram_budget_mb=3400,
    )
    assert budgets["profile_a_local"]["joint_vram_mb"] == 2200
    assert budgets["profile_a_local"]["vram_headroom_mb"] == 1473
    assert budgets["profile_a_local"]["fits_vram_budget"] is True
    assert budgets["profile_b_hybrid"]["fits_vram_budget"] is True

    # If ASR tried to occupy 1500 MiB VRAM alongside local LLM (2200 MiB), joint budget flags overflow
    over = compute_joint_memory_budgets(
        [{"model": "small", "vram_delta_mb": 1500, "rss_delta_mb": 500.0}],
        [{"model": "pt_BR-cadu-medium", "vram_delta_mb": 0, "rss_delta_mb": 165.0}],
        free_vram_mb=3673,
        max_vram_budget_mb=3400,
    )
    assert over["profile_a_local"]["joint_vram_mb"] == 3700
    assert over["profile_a_local"]["fits_vram_budget"] is False
    assert over["profile_b_hybrid"]["fits_vram_budget"] is True
