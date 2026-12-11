"""Audio measurements used to drive the voice reactive orb."""

import io
import math
import wave

import numpy as np

from backend.speech.audio_features import measure_pcm_s16le
from backend.wake_daemon import speech_playback_features


def _tone(amplitude: float, frequency: float = 220.0, duration: float = 0.4) -> bytes:
    time = np.arange(int(8000 * duration)) / 8000
    return (np.sin(2 * math.pi * frequency * time) * amplitude * 32767).astype(np.int16).tobytes()


def test_voice_level_tracks_loudness_and_pitch() -> None:
    quiet, quiet_pitch = measure_pcm_s16le(_tone(0.06), 8000)
    loud, loud_pitch = measure_pcm_s16le(_tone(0.3), 8000)
    assert loud > quiet * 3
    assert abs(quiet_pitch - 220) < 8
    assert abs(loud_pitch - 220) < 8
    assert measure_pcm_s16le(bytes(len(_tone(0.3))), 8000) == (0.0, 0.0)


def test_global_playback_decodes_voice_features() -> None:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(8000)
        wav.writeframes(_tone(0.3, 180))
    features = speech_playback_features(buffer.getvalue())
    assert len(features) >= 4
    assert max(level for level, _ in features) > 0.5
    assert any(abs(pitch - 180) < 10 for _, pitch in features)
