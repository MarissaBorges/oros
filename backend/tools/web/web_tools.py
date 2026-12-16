"""Authorized web search and content extraction with SSRF protection and untrusted isolation."""

from __future__ import annotations

import contextvars
import hashlib
import ipaddress
import json
from typing import Any, Callable
from urllib.parse import urlparse

from pydantic import Field

from backend import research as legacy_research
from backend.cognition.tool_use import ToolDefinition, ToolRegistry
from backend.config.config_manager import ConfigManager
from backend.contracts.common import BaseContract, utc_now
from backend.contracts.policies import PermissionLevel
from backend.knowledge.context_manager import sanitize_source_id
from backend.research_runtime.connectors import SearchConnector
from backend.security.execution_gateway import ActionOutcome
from backend.security.input_validation import isolate_external

SearchCallable = Callable[[str, int], list[dict[str, Any]]]
ExtractCallable = Callable[[str, int], dict[str, Any]]
_CONTEXT_SEARCH_CALLBACK: contextvars.ContextVar[Callable[[str], dict[str, Any]] | None] = (
    contextvars.ContextVar("oros_web_search_ctx_callback", default=None)
)


def _default_search_connector(
    config_manager: ConfigManager | None,
) -> SearchConnector:
    """Conector padrão: SearXNG com fallback DuckDuckGo e validação SSRF."""
    return SearchConnector(config_manager=config_manager)

_BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "0.0.0.0",
        "metadata.google.internal",
        "metadata.goog",
    }
)

WEB_SEARCH_PARAMETERS: dict[str, Any] = {
    "type": "object",
    "properties": {
        "query": {"type": "string", "minLength": 1, "maxLength": 500},
        "max_results": {"type": "integer", "minimum": 1, "maximum": 20},
        "save_to_vault": {"type": "boolean"},
    },
    "required": ["query"],
    "additionalProperties": False,
}

WEB_EXTRACT_PARAMETERS: dict[str, Any] = {
    "type": "object",
    "properties": {
        "url": {"type": "string", "minLength": 1, "maxLength": 2000},
        "max_chars": {"type": "integer", "minimum": 200, "maximum": 20000},
    },
    "required": ["url"],
    "additionalProperties": False,
}


class WebSearchInput(BaseContract):
    """Strict input contract for gateway-authorized web searches."""

    query: str = Field(min_length=1, max_length=500)
    max_results: int = Field(default=5, ge=1, le=20)
    save_to_vault: bool = False


class WebExtractInput(BaseContract):
    """Strict input contract for gateway-authorized web page extraction."""

    url: str = Field(min_length=1, max_length=2000)
    max_chars: int = Field(default=6000, ge=200, le=20000)


def validate_public_http_url(url: str) -> str:
    """Validate that ``url`` targets an external HTTP(S) host and blocks SSRF targets."""
    cleaned = url.strip()
    if not cleaned or any(ord(ch) < 32 or ch == "\x7f" for ch in cleaned):
        raise ValueError("Invalid URL characters")
    parsed = urlparse(cleaned)
    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https"}:
        raise ValueError(f"Unsupported URL scheme: '{scheme or 'empty'}'")
    if parsed.username or parsed.password:
        raise ValueError("Embedded URL credentials are not allowed")
    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname or not parsed.netloc:
        raise ValueError("URL must include a valid host")
    if (
        hostname in _BLOCKED_HOSTNAMES
        or hostname.endswith(".localhost")
        or hostname.endswith(".local")
        or hostname.endswith(".internal")
    ):
        raise ValueError(f"Blocked internal/local hostname: '{hostname}'")
    try:
        ip_obj = ipaddress.ip_address(hostname)
    except ValueError:
        ip_obj = None
    if ip_obj is not None and (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    ):
        raise ValueError(f"Blocked non-public IP address: '{hostname}'")
    return cleaned


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _is_strict_offline(config_manager: ConfigManager | None, allow_in_strict_offline: bool) -> bool:
    if allow_in_strict_offline or config_manager is None:
        return False
    return config_manager.get().system.offline_mode == "strict"


def build_web_search_handler(
    *,
    config_manager: ConfigManager | None = None,
    search_fn: SearchCallable | None = None,
    allow_in_strict_offline: bool = False,
) -> Callable[[dict[str, Any]], ActionOutcome]:
    """Create the ExecutionGateway-backed handler for ``web_search``."""
    runner = search_fn
    if runner is None:
        connector = _default_search_connector(config_manager)

        def runner(query: str, max_results: int) -> list[dict[str, Any]]:
            results = connector.search(query, limit=max_results)
            return [r.to_dict() for r in results]

    def _handle(args: dict[str, Any]) -> ActionOutcome:
        req = WebSearchInput.model_validate(args)
        if _is_strict_offline(config_manager, allow_in_strict_offline):
            return ActionOutcome(
                success=False,
                observed_result=json.dumps(
                    {
                        "error": "Web search disabled in strict offline mode",
                        "offline_mode": "strict",
                        "query": req.query,
                        "results": [],
                    },
                    ensure_ascii=False,
                ),
                goal_met=False,
            )
        try:
            ctx_cb = _CONTEXT_SEARCH_CALLBACK.get()
            if ctx_cb is not None and search_fn is None:
                data = ctx_cb(req.query)
                raw_results = list(data.get("sources") or [])
            else:
                raw_results = runner(req.query, req.max_results)
        except Exception as exc:
            return ActionOutcome(
                success=False,
                observed_result=json.dumps(
                    {
                        "error": f"{type(exc).__name__}: {exc}",
                        "query": req.query,
                        "results": [],
                    },
                    ensure_ascii=False,
                ),
                goal_met=False,
            )

        fetched_at = utc_now().isoformat()
        normalized: list[dict[str, Any]] = []
        skipped: list[str] = []
        for item in raw_results or []:
            if not isinstance(item, dict):
                continue
            raw_url = str(item.get("url") or "").strip()
            try:
                safe_url = validate_public_http_url(raw_url)
            except ValueError as exc:
                skipped.append(f"{raw_url or '<empty>'}: {exc}")
                continue
            title = str(item.get("title") or safe_url).strip() or safe_url
            snippet = str(item.get("snippet") or item.get("text") or "").strip()
            source_ref = f"web:{safe_url}"
            safe_id = sanitize_source_id(source_ref)
            body = f"Título: {title}\nURL: {safe_url}\nResumo: {snippet}".strip()
            isolated = isolate_external(safe_id, body, max_chars=2000)
            normalized.append(
                {
                    "title": title,
                    "url": safe_url,
                    "snippet": snippet,
                    "source_ref": source_ref,
                    "safe_source_id": safe_id,
                    "isolated_record": isolated,
                    "sha256": _sha256_text(body),
                }
            )
            if len(normalized) >= req.max_results:
                break

        payload: dict[str, Any] = {
            "query": req.query,
            "fetched_at": fetched_at,
            "trust": "untrusted",
            "result_count": len(normalized),
            "source_refs": [entry["source_ref"] for entry in normalized],
            "results": normalized,
            "skipped_urls": skipped,
        }
        if req.save_to_vault:
            try:
                from backend.research import create_report
                from backend.shell import load_config
                from backend.vault import Vault

                cfg = load_config()
                if cfg.get("vault"):
                    payload["report"] = create_report(req.query, normalized, Vault(cfg["vault"]).root)
            except Exception:
                payload["report"] = None
        return ActionOutcome(
            success=True,
            observed_result=json.dumps(payload, ensure_ascii=False),
            goal_met=bool(normalized),
        )

    return _handle


def build_web_extract_handler(
    *,
    config_manager: ConfigManager | None = None,
    extract_fn: ExtractCallable | None = None,
    allow_in_strict_offline: bool = False,
) -> Callable[[dict[str, Any]], ActionOutcome]:
    """Create the ExecutionGateway-backed handler for ``web_extract``."""
    runner = extract_fn
    if runner is None:
        connector = _default_search_connector(config_manager)

        def runner(url: str, max_chars: int = 6000) -> dict[str, Any]:
            return connector.extract(url, max_chars=max_chars)

    def _handle(args: dict[str, Any]) -> ActionOutcome:
        req = WebExtractInput.model_validate(args)
        try:
            safe_url = validate_public_http_url(req.url)
        except ValueError as exc:
            return ActionOutcome(
                success=False,
                observed_result=json.dumps(
                    {
                        "error": f"Invalid or unsafe URL: {exc}",
                        "url": req.url,
                        "results": [],
                    },
                    ensure_ascii=False,
                ),
                goal_met=False,
            )

        if _is_strict_offline(config_manager, allow_in_strict_offline):
            return ActionOutcome(
                success=False,
                observed_result=json.dumps(
                    {
                        "error": "Web extraction disabled in strict offline mode",
                        "offline_mode": "strict",
                        "url": safe_url,
                        "results": [],
                    },
                    ensure_ascii=False,
                ),
                goal_met=False,
            )

        try:
            extracted = runner(safe_url, req.max_chars)
        except Exception as exc:
            return ActionOutcome(
                success=False,
                observed_result=json.dumps(
                    {
                        "error": f"{type(exc).__name__}: {exc}",
                        "url": safe_url,
                        "results": [],
                    },
                    ensure_ascii=False,
                ),
                goal_met=False,
            )

        if not isinstance(extracted, dict) or not extracted.get("ok"):
            error_msg = (
                str(extracted.get("error"))
                if isinstance(extracted, dict) and extracted.get("error")
                else "Web extraction failed"
            )
            return ActionOutcome(
                success=False,
                observed_result=json.dumps(
                    {"error": error_msg, "url": safe_url, "results": []},
                    ensure_ascii=False,
                ),
                goal_met=False,
            )

        title = str(extracted.get("title") or safe_url).strip() or safe_url
        text = str(extracted.get("text") or "").strip()[: req.max_chars]
        source_ref = f"web:{safe_url}"
        safe_id = sanitize_source_id(source_ref)
        isolated = isolate_external(safe_id, text or title, max_chars=min(req.max_chars, 6000))
        fetched_at = utc_now().isoformat()
        payload = {
            "url": safe_url,
            "title": title,
            "text": text,
            "snippet": text[:400],
            "source_ref": source_ref,
            "safe_source_id": safe_id,
            "isolated_record": isolated,
            "sha256": _sha256_text(text),
            "fetched_at": fetched_at,
            "trust": "untrusted",
            "source_refs": [source_ref],
        }
        return ActionOutcome(
            success=True,
            observed_result=json.dumps(payload, ensure_ascii=False),
            goal_met=bool(text),
        )

    return _handle


def register_web_tools(
    tool_registry: ToolRegistry,
    *,
    config_manager: ConfigManager | None = None,
    search_fn: SearchCallable | None = None,
    extract_fn: ExtractCallable | None = None,
    allow_in_strict_offline: bool = False,
) -> tuple[str, str]:
    """Register ``web_search`` and ``web_extract`` in ``tool_registry`` (and its ExecutionGateway)."""
    definitions = (
        ToolDefinition(
            name="web_search",
            description="Search external public web sources via controlled gateway with untrusted isolation.",
            parameters=WEB_SEARCH_PARAMETERS,
            domain="research",
            permission=PermissionLevel.P0,
            specialist="knowledge",
            handler=build_web_search_handler(
                config_manager=config_manager,
                search_fn=search_fn,
                allow_in_strict_offline=allow_in_strict_offline,
            ),
        ),
        ToolDefinition(
            name="web_extract",
            description="Extract bounded text from a public HTTP(S) web page via controlled gateway.",
            parameters=WEB_EXTRACT_PARAMETERS,
            domain="research",
            permission=PermissionLevel.P0,
            specialist="knowledge",
            handler=build_web_extract_handler(
                config_manager=config_manager,
                extract_fn=extract_fn,
                allow_in_strict_offline=allow_in_strict_offline,
            ),
        ),
    )
    existing = {spec.name for spec in tool_registry.list_tools()}
    for definition in definitions:
        if definition.name not in existing:
            tool_registry.register(definition)
    return ("web_search", "web_extract")
