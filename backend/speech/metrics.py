"""ASR evaluation metrics: WER, CER, key-term recall, and incorrect correction rate."""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Sequence


def _strip_accents(text: str) -> str:
    nfd = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")


def normalize_for_asr_eval(text: str, *, fold_accents: bool = False) -> str:
    """Normalize punctuation and whitespace for deterministic WER/CER comparison."""
    cleaned = (text or "").replace("O.R.O.S.", "OROS").casefold()
    if fold_accents:
        cleaned = _strip_accents(cleaned)
    cleaned = re.sub(r"[^\w\s./-]", " ", cleaned, flags=re.UNICODE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _edit_distance(seq_a: Sequence[str], seq_b: Sequence[str]) -> int:
    if not seq_a:
        return len(seq_b)
    if not seq_b:
        return len(seq_a)
    prev = list(range(len(seq_b) + 1))
    for i, item_a in enumerate(seq_a, start=1):
        curr = [i]
        for j, item_b in enumerate(seq_b, start=1):
            cost = 0 if item_a == item_b else 1
            curr.append(min(curr[-1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def compute_wer(reference: str, hypothesis: str, *, fold_accents: bool = False) -> float:
    """Compute Word Error Rate between reference and hypothesis strings."""
    ref_words = normalize_for_asr_eval(reference, fold_accents=fold_accents).split()
    hyp_words = normalize_for_asr_eval(hypothesis, fold_accents=fold_accents).split()
    if not ref_words:
        return 0.0 if not hyp_words else 1.0
    return round(_edit_distance(ref_words, hyp_words) / len(ref_words), 4)


def compute_cer(reference: str, hypothesis: str, *, fold_accents: bool = False) -> float:
    """Compute Character Error Rate between reference and hypothesis strings."""
    ref_chars = list(normalize_for_asr_eval(reference, fold_accents=fold_accents))
    hyp_chars = list(normalize_for_asr_eval(hypothesis, fold_accents=fold_accents))
    if not ref_chars:
        return 0.0 if not hyp_chars else 1.0
    return round(_edit_distance(ref_chars, hyp_chars) / len(ref_chars), 4)


def compute_key_term_recall(
    reference: str,
    hypothesis: str,
    terms: Sequence[str],
) -> tuple[int, int, float]:
    """Measure how many expected technical terms in ``reference`` survive in ``hypothesis``."""
    ref_norm = normalize_for_asr_eval(reference, fold_accents=True)
    hyp_norm = normalize_for_asr_eval(hypothesis, fold_accents=True)
    expected: list[str] = []
    seen: set[str] = set()
    for term in terms:
        norm_term = normalize_for_asr_eval(term, fold_accents=True)
        if not norm_term or norm_term in seen:
            continue
        if re.search(rf"(?<!\w){re.escape(norm_term)}(?!\w)", ref_norm):
            seen.add(norm_term)
            expected.append(norm_term)
    if not expected:
        return 0, 0, 1.0
    matched = sum(
        1
        for norm_term in expected
        if re.search(rf"(?<!\w){re.escape(norm_term)}(?!\w)", hyp_norm)
    )
    return matched, len(expected), round(matched / len(expected), 4)


def compute_incorrect_correction_rate(
    samples: Sequence[tuple[str, str, str]],
) -> dict[str, Any]:
    """Measure how often post-correction worsens WER vs raw ASR output.

    Each tuple in ``samples`` is ``(reference, raw_hypothesis, corrected_hypothesis)``.
    """
    modified = 0
    incorrect = 0
    total = len(samples)
    for reference, raw_hyp, corr_hyp in samples:
        norm_raw = normalize_for_asr_eval(raw_hyp)
        norm_corr = normalize_for_asr_eval(corr_hyp)
        if norm_raw == norm_corr:
            continue
        modified += 1
        wer_raw = compute_wer(reference, raw_hyp, fold_accents=True)
        wer_corr = compute_wer(reference, corr_hyp, fold_accents=True)
        if wer_corr > wer_raw:
            incorrect += 1

    rate_over_total = round(incorrect / total, 4) if total else 0.0
    rate_over_modified = round(incorrect / modified, 4) if modified else 0.0
    return {
        "total_samples": total,
        "modified_samples": modified,
        "incorrect_corrections": incorrect,
        "incorrect_correction_rate": rate_over_total,
        "incorrect_over_modified_rate": rate_over_modified,
    }
