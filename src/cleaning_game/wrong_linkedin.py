"""Wrong-LinkedIn candidates: search on the last-contacted email, keep same-name people."""

from __future__ import annotations

import re
from typing import List, Optional

from .interfaces import ProfileSource, WebSearch
from .models import MAX_CANDIDATES, Candidate

_SLUG = re.compile(r"linkedin\.com/in/([^/?#]+)", re.I)


def slug_of(url: str) -> str:
    """Canonical '/in/<slug>' key, lower-case, so www/trailing-slash variants compare equal."""
    m = _SLUG.search(url or "")
    return m.group(1).lower() if m else ""


def canonical_url(url: str) -> str:
    """'https://www.linkedin.com/in/<slug>' or '' when the URL is not a profile."""
    s = slug_of(url)
    return f"https://www.linkedin.com/in/{s}" if s else ""


def _name_tokens(name: str) -> set:
    return {t for t in re.findall(r"[a-z]+", (name or "").lower()) if len(t) >= 2}


def find_candidates(
    search: WebSearch, profiles: ProfileSource, *, full_name: str, last_email: str,
    current_url: str, limit: int = MAX_CANDIDATES,
) -> List[Candidate]:
    """Up to ``limit`` alternative profiles for a contact the client flagged as the wrong person.

    The search anchor is the last-contacted email alone (the name is only a fallback when
    there is no email): the email is what ties the contact to the client's inbox. The
    contact's own current profile is excluded, and candidates must share a first or last
    name token with the contact, which drops their colleagues.
    """
    query = f"{(last_email or full_name).strip()} LinkedIn"
    own = slug_of(current_url)
    want = _name_tokens(full_name)
    seen, out = set(), []
    for link in search.search(query):
        slug = slug_of(link)
        if not slug or slug == own or slug in seen:
            continue
        seen.add(slug)
        prof: Optional[Candidate] = profiles.get_profile(canonical_url(link))
        if not prof or (want and not (want & _name_tokens(prof.full_name))):
            continue
        out.append(prof)
        if len(out) >= limit:
            break
    return out
