"""RapidAPI Professional Network Data: profile lookup for candidates and for the swap.

Endpoint: GET https://{RAPIDAPI_HOST}/get-profile-data-by-url?url=...
Headers: x-rapidapi-key, x-rapidapi-host. Billing model: one call per request.
"""

from __future__ import annotations

import os
import urllib.parse
from typing import Any, Dict, Optional

from ..models import Candidate, Position
from .http import Transport, env_key, urllib_transport


def _ym(d: Dict[str, Any]) -> str:
    y, m = (d or {}).get("year") or 0, (d or {}).get("month") or 0
    return f"{y:04d}-{m:02d}" if y and m else ""


def parse_profile(url: str, raw: Dict[str, Any]) -> Candidate:
    """Map the profile payload to a ``Candidate``. Current role = first open position."""
    positions = [
        Position(company=(p.get("companyName") or "").strip(),
                 title=(p.get("title") or "").strip(),
                 start=_ym(p.get("start") or {}), end=_ym(p.get("end") or {}))
        for p in raw.get("position") or []
    ]
    current = next((p for p in positions if not p.end), positions[0] if positions else None)
    name = " ".join(x for x in (raw.get("firstName"), raw.get("lastName")) if x)
    return Candidate(linkedin_url=url, full_name=name, headline=raw.get("headline") or "",
                     company=current.company if current else "",
                     headshot_url=raw.get("profilePicture") or "", positions=positions)


class RapidAPILinkedIn:
    """Implements ``ProfileSource`` against RapidAPI Professional Network Data."""

    def __init__(self, api_key: Optional[str] = None, host: Optional[str] = None,
                 transport: Transport = urllib_transport):
        self._key = api_key or env_key("RAPIDAPI_KEY")
        self._host = host or os.environ.get("RAPIDAPI_HOST") or env_key("RAPIDAPI_HOST")
        self._send = transport

    def get_profile(self, linkedin_url: str) -> Optional[Candidate]:
        """Fetch and parse one profile; None when the API has nothing."""
        query = urllib.parse.urlencode({"url": linkedin_url})
        url = f"https://{self._host}/get-profile-data-by-url?{query}"
        headers = {"x-rapidapi-key": self._key, "x-rapidapi-host": self._host}
        raw = self._send("GET", url, headers, None)
        if isinstance(raw, dict) and isinstance(raw.get("data"), dict):
            raw = raw["data"]
        return parse_profile(linkedin_url, raw) if isinstance(raw, dict) and raw else None
