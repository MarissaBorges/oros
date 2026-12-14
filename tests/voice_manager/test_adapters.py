"""Edge streaming retries only before any audio is emitted."""

import asyncio
import sys
import time
from types import SimpleNamespace

from backend.voice_manager.adapters import EdgeTtsAdapter
from backend.voice_manager.config import VoiceConfigurationManager


def test_edge_stream_retries_initial_failure_without_duplicate_audio(tmp_path, monkeypatch):
    attempts = []

    class Connector:
        closed = False

        def __init__(self, **_kwargs):
            pass

        async def close(self):
            self.closed = True

    class Communicate:
        def __init__(self, **_kwargs):
            pass

        async def stream(self):
            attempts.append(len(attempts) + 1)
            if len(attempts) == 1:
                raise ConnectionError("first attempt failed")
            yield {"type": "audio", "data": b"first"}
            yield {"type": "audio", "data": b"second"}

    monkeypatch.setitem(sys.modules, "aiohttp", SimpleNamespace(TCPConnector=Connector))
    monkeypatch.setitem(sys.modules, "edge_tts", SimpleNamespace(Communicate=Communicate))
    config = VoiceConfigurationManager(tmp_path / "config.json", legacy_path=None).get()

    assert list(EdgeTtsAdapter().stream("Hello", config, execution_id="retry")) == [b"first", b"second"]
    assert attempts == [1, 2]


def test_edge_stream_cancel_stops_consumer_promptly(tmp_path, monkeypatch):
    class Connector:
        closed = False

        def __init__(self, **_kwargs):
            pass

        async def close(self):
            self.closed = True

    class Communicate:
        def __init__(self, **_kwargs):
            pass

        async def stream(self):
            yield {"type": "audio", "data": b"first"}
            await asyncio.sleep(1)
            yield {"type": "audio", "data": b"late"}

    monkeypatch.setitem(sys.modules, "aiohttp", SimpleNamespace(TCPConnector=Connector))
    monkeypatch.setitem(sys.modules, "edge_tts", SimpleNamespace(Communicate=Communicate))
    config = VoiceConfigurationManager(tmp_path / "config.json", legacy_path=None).get()
    adapter = EdgeTtsAdapter()
    stream = adapter.stream("Hello", config, execution_id="cancel")
    assert next(stream) == b"first"
    started = time.monotonic()
    assert adapter.cancel("cancel")
    assert list(stream) == []
    assert time.monotonic() - started < 0.7
