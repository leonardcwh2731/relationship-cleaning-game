"""Data shapes and the production constants the game is built around."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

# --- Production values -------------------------------------------------------------------
PAGE1_SIZE = 10            # production value: the untimed test page
PAGE_SIZE = 100            # production value: contacts per page after page 1
PAGE_SECONDS = 240         # production value: ~4:00 target per timed page
TOKEN_TTL_DAYS = 14        # production value: sliding link expiry
SLIDE_MIN_GAIN_SECONDS = 3600  # production value: only write a new expiry when it gains > 1h
CODE_DIGITS = 6            # production value: numeric one-time code length
RESUGGEST_COOLDOWN_DAYS = 183  # first production rule; later 2 years since last contact
MAX_CANDIDATES = 3         # production value: wrong-LinkedIn candidates shown inline

RELATIONSHIP_TYPES = ("client", "prospect", "connector")
SUGGESTIONS = ("important", "do_not_contact", "wrong_linkedin")
REL_TO_TIER = {"client": "A", "prospect": "B", "connector": "C"}
CONNECTOR_SUBTYPES = (
    "peer", "vendor", "partner", "freelancer", "event-connection", "former-coworker", "cc-only",
)


@dataclass
class Position:
    """One past role on a LinkedIn profile. Dates are 'YYYY-MM' (end empty = open)."""

    company: str
    title: str
    start: str
    end: str = ""


@dataclass
class Contact:
    """A contact row as the onboarding pipeline left it (the AI's view, pre-game)."""

    pk: str
    client_email: str
    full_name: str
    job_title: str
    company: str
    linkedin_url: str
    work_email: str
    email_status: str = "verified"
    headshot_url: str = ""
    last_interaction_date: str = ""          # YYYY-MM-DD
    last_suggested_at: str = ""              # YYYY-MM-DD or empty
    current_start: str = ""                  # YYYY-MM of the current role
    past_positions: List[Position] = field(default_factory=list)
    relationship_type: str = "connector"     # pre-game AI verdict
    sub_relationship_type: str = ""
    reactivation_quality: str = "low"        # high / medium / low
    job_changed: bool = False
    has_billing_relationship: bool = False
    project_count: int = 0
    narrative: str = ""
    prior_score: float = 0.0                 # pre-game rank score, used as the tie-break
    tier: str = ""
    intended_tier: str = ""
    do_not_contact: bool = False
    important: bool = False
    rank: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        """Plain dict (positions included) for JSON and SQLite."""
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> Contact:
        """Inverse of :meth:`to_dict`; unknown keys are ignored."""
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        data = {k: v for k, v in d.items() if k in known}
        data["past_positions"] = [
            p if isinstance(p, Position) else Position(**p)
            for p in (d.get("past_positions") or [])
        ]
        return cls(**data)


@dataclass
class Verdict:
    """The client's (or the seeded AI's) answer for one contact. Lives in its own table."""

    client_email: str
    pk: str
    relationship_type: str = ""
    suggestion: str = ""                 # important / do_not_contact / wrong_linkedin / ""
    wrong_linkedin_blank: bool = False   # flagged wrong, no replacement picked (yet)
    tier_override: str = ""              # informational: the tier this verdict maps to
    is_preview: bool = False
    seeded_at: str = ""
    reviewed_at: str = ""
    applied_at: str = ""


@dataclass
class Candidate:
    """A possible correct LinkedIn profile for a wrong-LinkedIn contact."""

    linkedin_url: str
    full_name: str
    headline: str = ""
    company: str = ""
    headshot_url: str = ""
    positions: List[Position] = field(default_factory=list)
