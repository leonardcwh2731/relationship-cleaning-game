"""Serper.dev Google search: finds candidate LinkedIn profiles for a wrong-LinkedIn row.

Endpoint: POST https://google.serper.dev/search with the X-API-KEY header.
Billing model: one call per search.
"""

from __future__ import annotations

import json
from typing import List, Optional

from .http import Transport, env_key, urllib_transport

ENDPOINT = "https://google.serper.dev/search"


class SerperSearch:
    """Implements ``WebSearch`` against Serper.dev."""

    def __init__(self, api_key: Optional[str] = None, transport: Transport = urllib_transport):
        self._key = api_key or env_key("SERPER_API_KEY")
        self._send = transport

    def search(self, query: str) -> List[str]:
        """Return organic result links for ``query``."""
        headers = {"X-API-KEY": self._key, "Content-Type": "application/json"}
        body = json.dumps({"q": query, "num": 10}).encode()
        data = self._send("POST", ENDPOINT, headers, body) or {}
        return [r["link"] for r in data.get("organic") or [] if r.get("link")]
