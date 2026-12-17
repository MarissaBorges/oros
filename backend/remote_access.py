"""Authenticate requests that reach OROS through a remote host address."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path

from django.http import HttpRequest, HttpResponse, HttpResponseRedirect, JsonResponse


ROOT = Path(__file__).resolve().parent.parent
TOKEN_FILE = ROOT / "data" / "remote-access-token"
COOKIE_NAME = "oros_remote_session"
SESSION_SECONDS = 7 * 24 * 60 * 60
_FAILED_LOGINS: dict[str, list[float]] = {}


def remote_token() -> str:
    configured = os.getenv("OROS_REMOTE_TOKEN", "").strip()
    if configured:
        return configured
    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        pass
    else:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(secrets.token_urlsafe(32) + "\n")
    return TOKEN_FILE.read_text(encoding="utf-8").strip()


def _local_request(request: HttpRequest) -> bool:
    host = request.get_host().split(":", 1)[0].strip("[]").lower()
    address = request.META.get("REMOTE_ADDR", "")
    return address in {"127.0.0.1", "::1"} and host in {"127.0.0.1", "localhost", "::1", "testserver"}


def _session_cookie(nonce: str, expires: int) -> str:
    message = f"{nonce}:{expires}"
    signature = hmac.new(remote_token().encode(), message.encode(), hashlib.sha256).hexdigest()
    return f"{message}:{signature}"


def _authenticated_nonce(request: HttpRequest) -> str | None:
    parts = request.COOKIES.get(COOKIE_NAME, "").split(":")
    if len(parts) != 3:
        return None
    nonce, expires_text, signature = parts
    try:
        expires = int(expires_text)
    except ValueError:
        return None
    if expires <= time.time() or expires > time.time() + SESSION_SECONDS:
        return None
    expected = _session_cookie(nonce, expires).rsplit(":", 1)[1]
    return nonce if hmac.compare_digest(signature, expected) else None


def _same_origin(request: HttpRequest) -> bool:
    origin = request.headers.get("Origin")
    return not origin or origin == f"{'https' if request.is_secure() else 'http'}://{request.get_host()}"


class RemoteAccessMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request: HttpRequest):
        if _local_request(request):
            # AUD-02: loopback alone is not trust. A malicious page can POST
            # text/plain (no preflight) to 127.0.0.1; reject cross-origin
            # writes here too, not only on the authenticated remote path.
            if request.method not in {"GET", "HEAD", "OPTIONS"} and not _same_origin(request):
                return JsonResponse({"ok": False, "error": "Origem inválida."}, status=403)
            request.remote_auth_id = "local"
            return self.get_response(request)
        if request.path in {"/remote-login", "/api/remote-auth/login"}:
            return self.get_response(request)
        nonce = _authenticated_nonce(request)
        if nonce is None:
            if request.path.startswith("/api/"):
                return JsonResponse({"ok": False, "error": "Autenticação remota necessária."}, status=401)
            return HttpResponseRedirect("/remote-login")
        if request.method not in {"GET", "HEAD", "OPTIONS"} and not _same_origin(request):
            return JsonResponse({"ok": False, "error": "Origem inválida."}, status=403)
        request.remote_auth_id = nonce
        return self.get_response(request)


def login_page(request: HttpRequest) -> HttpResponse:
    if _local_request(request) or _authenticated_nonce(request):
        return HttpResponseRedirect("/")
    return HttpResponse("""<!doctype html><html lang="pt-BR"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>OROS · Acesso remoto</title><style>body{font:16px system-ui;background:#0b1020;color:#eef;display:grid;place-items:center;min-height:100vh;margin:0}
main{width:min(420px,90vw);padding:28px;background:#172137;border-radius:16px}input,button{box-sizing:border-box;width:100%;padding:12px;margin-top:12px;border-radius:8px}
button{background:#2cd4a5;border:0;font-weight:bold}p{color:#b9c5d9}</style><main><h1>OROS · Acesso remoto</h1>
<p>Digite o código de acesso exibido no notebook.</p><form id="login"><input id="token" type="password" autocomplete="off" required autofocus>
<button>Entrar</button></form><p id="error" role="alert"></p></main><script>
document.querySelector('#login').addEventListener('submit',async e=>{e.preventDefault();const error=document.querySelector('#error');error.textContent='';
try{const response=await fetch('/api/remote-auth/login',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({token:document.querySelector('#token').value})});if(!response.ok)throw new Error('Código inválido ou limite de tentativas atingido.');
location.replace('/');}catch(err){error.textContent=err.message}});
</script></html>""", content_type="text/html; charset=utf-8")


def login(request: HttpRequest) -> JsonResponse:
    if request.method != "POST" or not _same_origin(request):
        return JsonResponse({"ok": False, "error": "Requisição inválida."}, status=405)
    address = request.META.get("REMOTE_ADDR", "")
    now = time.time()
    attempts = [stamp for stamp in _FAILED_LOGINS.get(address, []) if now - stamp < 300]
    if len(attempts) >= 5:
        return JsonResponse({"ok": False, "error": "Muitas tentativas. Aguarde cinco minutos."}, status=429)
    try:
        supplied = str(json.loads(request.body or b"{}").get("token", ""))
    except (ValueError, TypeError):
        supplied = ""
    if not supplied or not hmac.compare_digest(supplied, remote_token()):
        attempts.append(now)
        _FAILED_LOGINS[address] = attempts
        return JsonResponse({"ok": False, "error": "Código inválido."}, status=401)
    _FAILED_LOGINS.pop(address, None)
    nonce = secrets.token_urlsafe(24)
    expires = int(now) + SESSION_SECONDS
    response = JsonResponse({"ok": True})
    response.set_cookie(COOKIE_NAME, _session_cookie(nonce, expires), max_age=SESSION_SECONDS,
                        httponly=True, secure=request.is_secure(), samesite="Strict")
    return response


def logout(request: HttpRequest) -> JsonResponse:
    if request.method != "POST":
        return JsonResponse({"ok": False}, status=405)
    response = JsonResponse({"ok": True})
    response.delete_cookie(COOKIE_NAME, samesite="Strict")
    return response
