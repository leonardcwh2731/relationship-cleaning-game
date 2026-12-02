"""Verdict -> tier mapping, the reachability overlay, and the global gapless rank."""

from __future__ import annotations

from typing import Iterable, List, Optional, Tuple

from .models import REL_TO_TIER, Contact

RANKED_TIERS = ("A", "B", "C")


def tier_for(relationship_type: str, suggestion: str) -> Optional[str]:
    """Map a game verdict to its tier.

    do_not_contact -> E (wins over everything); client -> A; prospect -> B; connector -> C.
    "important" and "wrong_linkedin" never change the tier here: important only lifts the
    contact to the top of its bucket, and wrong_linkedin is resolved on Submit.
    """
    if suggestion == "do_not_contact":
        return "E"
    return REL_TO_TIER.get(relationship_type or "")


def with_reachability(verdict_tier: Optional[str], email_status: str) -> Tuple[Optional[str], str]:
    """Overlay Tier D for an unreachable email and keep the would-be tier.

    Returns ``(tier, intended_tier)``. E is never overlaid: do-not-contact outranks
    "we have no address". A/B/C with a non-verified email becomes D and remembers the
    A/B/C so a later email recovery can restore it.
    """
    if verdict_tier in (None, "", "E"):
        return verdict_tier, ""
    if (email_status or "").lower() != "verified":
        return "D", verdict_tier
    return verdict_tier, ""


def assign_global_rank(contacts: Iterable[Contact]) -> List[Contact]:
    """Give every A/B/C contact one continuous, gapless rank 1..N, flowing A -> B -> C.

    Within a tier: important first, then the pre-game score (higher first), then name for a
    stable order. D and E contacts get ``rank = None``. Returns the ranked contacts in order.
    """
    pool = [c for c in contacts]
    for c in pool:
        if c.tier not in RANKED_TIERS:
            c.rank = None
    ranked = sorted(
        (c for c in pool if c.tier in RANKED_TIERS),
        key=lambda c: (RANKED_TIERS.index(c.tier), not c.important, -c.prior_score, c.full_name),
    )
    for i, c in enumerate(ranked, start=1):
        c.rank = i
    return ranked
