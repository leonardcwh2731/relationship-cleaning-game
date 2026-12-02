"""Building the review queue: the page-1 test picks, ordering, paging and the row card."""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Dict, Iterable, List, Optional, Tuple

from .models import PAGE1_SIZE, PAGE_SIZE, RESUGGEST_COOLDOWN_DAYS, Contact, Position, Verdict

_REACTIVATION_ORDER = {"high": 0, "medium": 1, "low": 2}
_DOMAIN_NOISE = {"com", "co", "io", "net", "org", "uk", "example", "mail", "www", "us"}


def _parse_day(s: str) -> Optional[date]:
    try:
        return date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def not_recently_suggested(c: Contact, today: date) -> bool:
    """True when the contact was never suggested, or last suggested over ~6 months ago."""
    d = _parse_day(c.last_suggested_at)
    return d is None or d < today - timedelta(days=RESUGGEST_COOLDOWN_DAYS)


def _page1_key(c: Contact) -> Tuple[bool, int, bool, bool, float]:
    return (
        not c.job_changed,                                            # job changers first
        _REACTIVATION_ORDER.get((c.reactivation_quality or "").lower(), 3),  # high -> low
        not (c.has_billing_relationship or c.project_count > 0),      # billing/project evidence
        not bool(c.headshot_url),                                     # has a headshot
        -c.prior_score,
    )


def page1_picks(
    contacts: Iterable[Contact], today: date, want: int = PAGE1_SIZE,
    verdicts: Optional[Dict[str, Verdict]] = None,
) -> List[str]:
    """Pick the PKs for the untimed 10-contact test page: the best digest candidates.

    Hard rule (the first production version): relationship type is ``client`` and not
    suggested in ~183 days. Production later required a headshot and two years since the last
    contact. Ranked by job
    change, reactivation quality high -> low, billing/project evidence, has a headshot.
    If fewer than ``want`` qualify, backfill from other Tier-A contacts under the same
    cooldown rule. Do-not-contact rows never appear. ``verdicts`` (the seeded pre-fill)
    wins over the contact row's own relationship type when present.
    """
    verdicts = verdicts or {}
    pool = [c for c in contacts if not c.do_not_contact and not_recently_suggested(c, today)]

    def rel(c: Contact) -> str:
        v = verdicts.get(c.pk)
        return (v.relationship_type if v and v.relationship_type else c.relationship_type) or ""

    clients = sorted((c for c in pool if rel(c) == "client"), key=_page1_key)
    picks = [c.pk for c in clients[:want]]
    if len(picks) < want:
        taken = set(picks)
        backfill = sorted((c for c in pool if c.tier == "A" and c.pk not in taken), key=_page1_key)
        picks += [c.pk for c in backfill[: want - len(picks)]]
    return picks


def order_queue(contacts: Iterable[Contact], page1: List[str]) -> List[Contact]:
    """Page-1 picks first (in pick order), then everyone else headshot-first, best score first."""
    by_pk = {c.pk: c for c in contacts}
    head = [by_pk[pk] for pk in page1 if pk in by_pk]
    taken = set(page1)
    tail = sorted(
        (c for c in by_pk.values() if c.pk not in taken),
        key=lambda c: (not bool(c.headshot_url), -c.prior_score, c.full_name),
    )
    return head + tail


def page_bounds(page: int, total: int, page1_size: int) -> Tuple[int, int]:
    """Slice ``[start, end)`` for a 0-based page: page 0 holds ``page1_size``, then 100 each."""
    if page <= 0:
        return 0, min(page1_size, total)
    start = page1_size + (page - 1) * PAGE_SIZE
    return min(start, total), min(start + PAGE_SIZE, total)


def page_count(total: int, page1_size: int) -> int:
    """Number of pages for ``total`` contacts with a short first page."""
    if total <= 0:
        return 0
    rest = max(0, total - page1_size)
    return 1 + (rest + PAGE_SIZE - 1) // PAGE_SIZE


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def _domain_tokens(email: str) -> List[str]:
    domain = email.rsplit("@", 1)[-1].lower() if "@" in (email or "") else ""
    return [_norm(p) for p in domain.split(".") if p and p not in _DOMAIN_NOISE and len(p) >= 3]


def _fmt_ym(ym: str) -> str:
    try:
        return date(int(ym[:4]), int(ym[5:7]), 1).strftime("%b %Y")
    except (TypeError, ValueError):
        return ""


def format_role(p: Position) -> str:
    """'Title · Company (Mon YYYY – Mon YYYY)'."""
    span = f"{_fmt_ym(p.start)} – {_fmt_ym(p.end) or 'present'}"
    return f"{p.title} · {p.company} ({span})"


def past_role_at_date(
    positions: List[Position], last_interaction: str, last_email: str = "",
    current_start: str = "",
) -> Optional[Position]:
    """The ONE past role the contact held when they last talked to the client, or None.

    First hit wins: (1) a past role whose company matches the last-contacted email's domain
    (the email is ground truth for where they were, and beats fuzzy LinkedIn dates);
    (2) if the last contact was on or after the current role's start, return None (the card
    already shows the current role); (3) the past role whose window contains the date;
    (4) the most recent past role that ended before the date.
    """
    li = str(last_interaction or "")[:7]
    if not re.match(r"^\d{4}-\d{2}$", li) or not positions:
        return None
    roles = [p for p in positions if re.match(r"^\d{4}-\d{2}", p.start or "")]
    tokens = _domain_tokens(last_email)
    for p in roles:
        co = _norm(p.company)
        if co and any(t in co or co in t for t in tokens):
            return p
    if re.match(r"^\d{4}-\d{2}", current_start or "") and li >= current_start[:7]:
        return None
    for p in roles:
        if p.start[:7] <= li and (not p.end or li <= p.end[:7]):
            return p
    ended = [p for p in roles if p.end and p.end[:7] <= li]
    return max(ended, key=lambda p: p.end[:7]) if ended else None


def last_contacted_label(last_interaction: str, today: date) -> str:
    """'Mar 2024 · 2 years ago' / 'Nov 2026 · this month' / '' when unknown."""
    d = _parse_day(last_interaction)
    if not d:
        return ""
    months = (today.year - d.year) * 12 + (today.month - d.month)
    if months <= 0:
        ago = "this month"
    elif months < 12:
        ago = f"{months} month{'s' if months != 1 else ''} ago"
    else:
        years = months // 12
        ago = f"{years} year{'s' if years != 1 else ''} ago"
    return f"{d.strftime('%b %Y')} · {ago}"


def card(c: Contact, verdict: Optional[Verdict], today: date) -> Dict[str, object]:
    """Everything one row of the list shows, plus the pre-highlighted verdict."""
    prev = past_role_at_date(c.past_positions, c.last_interaction_date, c.work_email,
                             c.current_start)
    return {
        "pk": c.pk,
        "name": c.full_name,
        "role": " · ".join(x for x in (c.job_title, c.company) if x),
        "headshot": c.headshot_url,
        "last_email": c.work_email,
        "last_contacted": last_contacted_label(c.last_interaction_date, today),
        "prev": f"Prev: {format_role(prev)}" if prev else "",
        "linkedin_url": c.linkedin_url,
        "relationship_type": (verdict.relationship_type if verdict else "") or "",
        "suggestion": (verdict.suggestion if verdict else "") or "",
    }
