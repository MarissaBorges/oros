"""Small audio measurements for visual voice feedback."""

from __future__ import annotations

import numpy as np


def measure_pcm_s16le(pcm: bytes, sample_rate: int) -> tuple[float, float]:
    """Return normalized loudness and an estimated fundamental pitch in Hz."""
    samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
    if samples.size < 160 or sample_rate <= 0:
        return 0.0, 0.0
    loudness = min(1.0, float(np.sqrt(np.mean(samples * samples))) * 7.0)
    if loudness < 0.04:
        return loudness, 0.0

    stride = max(1, round(sample_rate / 8000))
    wave = samples[::stride]
    rate = sample_rate / stride
    wave = wave[-min(wave.size, int(rate * 0.06)):]
    wave = wave - float(np.mean(wave))
    if wave.size < 120:
        return loudness, 0.0
    spectrum = np.fft.rfft(wave, n=wave.size * 2)
    correlation = np.fft.irfft(spectrum * np.conj(spectrum))[:wave.size]
    low_lag = max(1, int(rate / 450))
    high_lag = min(wave.size - 1, int(rate / 75))
    if high_lag <= low_lag:
        return loudness, 0.0
    lag = low_lag + int(np.argmax(correlation[low_lag:high_lag + 1]))
    strength = float(correlation[lag] / max(correlation[0], 1e-9))
    return loudness, round(rate / lag, 1) if strength >= 0.35 else 0.0
