import os
import socket
import subprocess
import time
from pathlib import Path

import httpx
import pytest

from backend.spector.channels import ChannelDeliveryError, WhatsAppWebBotAdapter


ROOT = Path(__file__).resolve().parent.parent.parent
BRIDGE_SCRIPT = ROOT / "services" / "spector-whatsapp-bridge" / "server.mjs"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_baileys_bridge_http_contract_with_whatsapp_adapter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    port = _free_port()
    token = "test-spector-bridge-secret"
    monkeypatch.setenv("SPECTOR_WHATSAPP_BOT_TOKEN", token)

    env = os.environ.copy()
    env.update(
        {
            "SPECTOR_WHATSAPP_HOST": "127.0.0.1",
            "SPECTOR_WHATSAPP_PORT": str(port),
            "SPECTOR_WHATSAPP_AUTH_DIR": str(tmp_path / "auth"),
            "SPECTOR_WHATSAPP_BOT_TOKEN": token,
            "SPECTOR_WHATSAPP_LOG_LEVEL": "silent",
        }
    )

    proc = subprocess.Popen(
        ["node", str(BRIDGE_SCRIPT)],
        cwd=str(BRIDGE_SCRIPT.parent),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    base_url = f"http://127.0.0.1:{port}"
    try:
        # Wait for HTTP server readiness
        deadline = time.monotonic() + 8.0
        ready = False
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                out, err = proc.communicate(timeout=2)
                raise AssertionError(f"Bridge exited prematurely ({proc.returncode}): {out}\n{err}")
            try:
                r = httpx.get(f"{base_url}/health", timeout=1.0)
                if r.status_code == 200:
                    assert r.json()["service"] == "spector-whatsapp-bridge"
                    ready = True
                    break
            except httpx.HTTPError:
                time.sleep(0.1)
        assert ready, "Baileys micro-bridge did not become ready in time"

        # Unauthenticated request to /session must be rejected with 401
        unauth = httpx.get(f"{base_url}/session", timeout=2.0)
        assert unauth.status_code == 401

        adapter = WhatsAppWebBotAdapter(base_url)
        try:
            session = adapter.get_session_status()
            assert session["connected"] is False
            assert session["status"] == "disconnected"
            assert session["provider"] == "whatsapp_web_bot"
            assert session["bot_url_configured"] is True

            # Sending while disconnected must fail cleanly (HTTP 503 -> ChannelDeliveryError)
            with pytest.raises(ChannelDeliveryError):
                adapter.send_message("+5511999990000", "Teste sem pareamento")

            # Delivery status query for unknown ID returns unknown cleanly
            st = adapter.get_delivery_status("unknown-msg-id")
            assert st.status == "unknown"

            # Disconnect endpoint resets state cleanly
            disc = adapter.disconnect_session()
            assert disc["connected"] is False
            assert disc["status"] == "disconnected"
        finally:
            adapter.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=2)
