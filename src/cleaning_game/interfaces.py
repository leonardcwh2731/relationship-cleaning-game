"""Small interfaces for every external tool. Mocks are the default; real adapters are opt-in."""

from __future__ import annotations

from typing import List, Optional

try:  # Python 3.8+ has Protocol in typing
    from typing import Protocol
except ImportError:  # pragma: no cover
    from typing_extensions import Protocol  # type: ignore

from .models import Candidate


class WebSearch(Protocol):
    """Google search returning result links (Serper.dev in production)."""

    def search(self, query: str) -> List[str]:
        """Return result URLs for ``query``."""
        ...


class ProfileSource(Protocol):
    """LinkedIn profile lookup (RapidAPI Professional Network Data in production)."""

    def get_profile(self, linkedin_url: str) -> Optional[Candidate]:
        """Return the profile behind ``linkedin_url``, or None."""
        ...


class Mailer(Protocol):
    """Transactional email (Postmark in production)."""

    def send(self, to: str, subject: str, html: str, tag: str = "") -> str:
        """Send one email; return a message id."""
        ...


class SubtypeClassifier(Protocol):
    """Connector sub-type classification (Claude Haiku in production)."""

    def classify(self, title: str, company: str, narrative: str) -> str:
        """Return one of ``models.CONNECTOR_SUBTYPES``."""
        ...
