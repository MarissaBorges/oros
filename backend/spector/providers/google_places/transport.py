"""Isolated HTTP transport for Google Places API (New), accessible only via ZeroCostGateway."""

from __future__ import annotations

from typing import Any

import httpx

from backend.spector.billing.google_places.policies import DirectTransportAccessError
from backend.spector.billing.google_places.sku_resolver import GooglePlacesRequestSpec
from backend.spector.billing.google_places.zero_cost_gateway import _verify_gateway_token
from backend.spector.security import redact_secrets, validate_public_url

_PLACES_BASE_URL = "https://places.googleapis.com/v1"


class GooglePlacesHTTPError(RuntimeError):
    """Sanitized HTTP error preserving GCP status/reason without leaking secrets."""

    def __init__(self, message: str, *, http_status: int, error_reason: str = "") -> None:
        super().__init__(message)
        self.http_status = http_status
        self.error_reason = error_reason


def _format_google_http_error(resp: httpx.Response) -> GooglePlacesHTTPError:
    reason = ""
    msg = ""
    try:
        body = resp.json()
        err = body.get("error") if isinstance(body, dict) else None
        if isinstance(err, dict):
            reason = str(err.get("status") or "").strip()
            msg = str(err.get("message") or "").strip()
            details = err.get("details")
            if isinstance(details, list):
                for item in details:
                    if isinstance(item, dict) and item.get("reason"):
                        reason = str(item["reason"]).strip()
                        break
    except Exception:
        msg = resp.reason_phrase or ""
    safe_reason = redact_secrets(reason)[:64]
    safe_msg = redact_secrets(msg or resp.reason_phrase or "http_error")[:180]
    label = f"HTTP {resp.status_code} ({safe_reason}): {safe_msg}" if safe_reason else f"HTTP {resp.status_code}: {safe_msg}"
    return GooglePlacesHTTPError(label, http_status=resp.status_code, error_reason=safe_reason)


class GooglePlacesTransport:
    """HTTP transport that strictly forbids direct invocation bypassing ZeroCostGateway."""

    def __init__(
        self,
        *,
        http_client: httpx.Client | None = None,
        timeout: float = 10.0,
    ) -> None:
        self.http_client = http_client
        self.timeout = timeout

    def send(
        self,
        request: GooglePlacesRequestSpec,
        *,
        api_key: str,
        field_mask_header: str,
        _gateway_token: object = None,
    ) -> dict[str, Any]:
        if not _verify_gateway_token(_gateway_token):
            raise DirectTransportAccessError(
                "Direct calls to GooglePlacesTransport are forbidden; route through ZeroCostGateway"
            )
        if not api_key.strip():
            raise ValueError("Google Places API key is required")

        endpoint = request.endpoint.lstrip("/")
        url = validate_public_url(f"{_PLACES_BASE_URL}/{endpoint}")
        headers = {
            "X-Goog-Api-Key": api_key.strip(),
            "Content-Type": "application/json",
        }
        if field_mask_header:
            headers["X-Goog-FieldMask"] = field_mask_header

        own_client = self.http_client is None
        client = self.http_client or httpx.Client(timeout=self.timeout)
        try:
            if endpoint in ("places:searchText", "places:searchNearby", "places:autocomplete"):
                resp = client.post(url, json=request.params, headers=headers)
            else:
                resp = client.get(url, headers=headers)
            if resp.status_code >= 400:
                raise _format_google_http_error(resp)
            data = resp.json()
            return data if isinstance(data, dict) else {"raw": data}
        finally:
            if own_client:
                client.close()
