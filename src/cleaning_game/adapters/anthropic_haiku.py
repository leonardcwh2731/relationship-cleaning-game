"""Anthropic Claude Haiku: picks a connector's sub-type once, on Submit.

Reads ANTHROPIC_API_KEY and optional ANTHROPIC_MODEL. Billing model: per token.
Requires the optional ``anthropic`` package (``pip install -e .[anthropic]``).
"""

from __future__ import annotations

import os
from typing import Optional

from ..models import CONNECTOR_SUBTYPES

DEFAULT_MODEL = "claude-haiku-4-5-20251001"

# example prompt, simplified
SYSTEM = (
    "You label how a contact relates to an agency founder who is NOT their client or prospect. "
    f"Answer with exactly one word from: {', '.join(CONNECTOR_SUBTYPES)}."
)


class HaikuSubtypeClassifier:
    """Implements ``SubtypeClassifier`` with Claude Haiku. Falls back to 'peer' on a bad answer."""

    def __init__(self, model: Optional[str] = None) -> None:
        import anthropic  # optional dependency

        self._client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
        self._model = model or os.environ.get("ANTHROPIC_MODEL") or DEFAULT_MODEL

    def classify(self, title: str, company: str, narrative: str) -> str:
        """One short call; the answer is checked against the allowed list."""
        msg = self._client.messages.create(
            model=self._model, max_tokens=10, system=SYSTEM,
            messages=[{"role": "user", "content": f"Title: {title}\nCompany: {company}\n"
                                                  f"Relationship notes: {narrative}"}],
        )
        word = "".join(getattr(b, "text", "") for b in msg.content).strip().lower()
        return word if word in CONNECTOR_SUBTYPES else "peer"
