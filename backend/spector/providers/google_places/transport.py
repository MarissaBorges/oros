"""Isolated HTTP transport for Google Places API (New), accessible only via ZeroCostGateway."""

from __future__ import annotations

from typing import Any

import httpx

from backend.spector.billing.google_places.policies import DirectTransportAccessError
from backend.spector.billing.google_places.sku_resolver import GooglePlacesRequestSpec
from backend.spector.billing.google_places.zero_cost_gateway import _verify_gateway_token
from backend.spector.security import validate_public_url

_PLACES_BASE_URL = "https://places.googleapis.com/v1"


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
            resp.raise_for_status()
            data = resp.json()
            return data if isinstance(data, dict) else {"raw": data}
        finally:
            if own_client:
                client.close()
