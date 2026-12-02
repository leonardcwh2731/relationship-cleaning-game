"""Mock adapters (the default). They read fixtures and never touch the network."""

from __future__ import annotations

import itertools
from typing import Dict, List, Optional

from ..models import Candidate, Position

_SUBTYPE_KEYWORDS = (
    ("freelance", "freelancer"),
    ("independent", "freelancer"),
    ("account executive", "vendor"),
    ("sales", "vendor"),
    ("partnership", "partner"),
    ("events", "event-connection"),
    ("coordinator", "cc-only"),
    ("assistant", "cc-only"),
)


class MockSearch:
    """``WebSearch`` over a fixture: query string -> result links."""

    def __init__(self, results: Dict[str, List[str]]):
        self._results = results
        self.queries: List[str] = []

    def search(self, query: str) -> List[str]:
        """Return fixture links; the query is recorded for assertions."""
        self.queries.append(query)
        key = query.replace(" LinkedIn", "").strip().lower()
        return list(self._results.get(key, []))


class MockProfiles:
    """``ProfileSource`` over a fixture: LinkedIn URL -> profile dict."""

    def __init__(self, profiles: Dict[str, dict]):
        self._profiles = profiles
        self.calls = 0

    def get_profile(self, linkedin_url: str) -> Optional[Candidate]:
        """Return the fixture profile, or None."""
        self.calls += 1
        raw = self._profiles.get(linkedin_url.rstrip("/"))
        if not raw:
            return None
        return Candidate(
            linkedin_url=linkedin_url.rstrip("/"), full_name=raw["full_name"],
            headline=raw.get("headline", ""), company=raw.get("company", ""),
            headshot_url=raw.get("headshot_url", ""),
            positions=[Position(**p) for p in raw.get("positions", [])],
        )


class MockMailer:
    """``Mailer`` that keeps sent emails in memory."""

    def __init__(self) -> None:
        self.outbox: List[dict] = []
        self._ids = itertools.count(1)

    def send(self, to: str, subject: str, html: str, tag: str = "") -> str:
        """Append to ``outbox`` and return a fake message id."""
        msg_id = f"mock-{next(self._ids)}"
        self.outbox.append({"to": to, "subject": subject, "html": html, "tag": tag, "id": msg_id})
        return msg_id


class MockSubtypeClassifier:
    """``SubtypeClassifier`` using title keywords; counts calls to prove it runs once."""

    def __init__(self) -> None:
        self.calls = 0

    def classify(self, title: str, company: str, narrative: str) -> str:
        """Keyword match on the title, else 'peer'."""
        self.calls += 1
        t = (title or "").lower()
        for word, subtype in _SUBTYPE_KEYWORDS:
            if word in t:
                return subtype
        if "former colleague" in (narrative or "").lower():
            return "former-coworker"
        return "peer"
