"""One-time numeric access codes with a 14-day sliding expiry.

The emailed link carries only a random numeric code. The code is looked up in a table that
maps it to the client, an expiry and an ``is_preview`` flag. No email address or signature
travels in the URL. Every authenticated call pushes the expiry forward, so a founder who
cleans over several days never loses the link mid-session.
"""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional, Tuple

from .models import CODE_DIGITS, SLIDE_MIN_GAIN_SECONDS, TOKEN_TTL_DAYS
from .store import Store

Clock = Callable[[], datetime]


def utcnow() -> datetime:
    """Timezone-aware now (injectable in tests)."""
    return datetime.now(timezone.utc)


def _random_code() -> str:
    return "".join(secrets.choice("0123456789") for _ in range(CODE_DIGITS))


def issue_code(store: Store, client_email: str, is_preview: bool = False,
               clock: Clock = utcnow, generate: Callable[[], str] = _random_code) -> str:
    """Mint and store a fresh code for ``client_email``.

    A short code can collide. A candidate that is still active for a DIFFERENT client is
    skipped, because overwriting it would hand that client's link to someone else.
    """
    now = clock()
    code = generate()
    for _ in range(8):
        existing = store.get_code(code)
        if not existing or existing["client_email"] == client_email or (
                datetime.fromisoformat(existing["expires_at"]) <= now):
            break
        code = generate()
    expires = now + timedelta(days=TOKEN_TTL_DAYS)
    store.put_code(code, client_email, expires.isoformat(), is_preview)
    return code


def resolve_code(store: Store, code: str, clock: Clock = utcnow) -> Tuple[Optional[str], bool]:
    """Return ``(client_email, is_preview)`` for a live code, else ``(None, False)``.

    A valid lookup slides the expiry to now + 14 days (written only when it gains over an hour).
    """
    row = store.get_code((code or "").strip())
    if not row:
        return None, False
    now = clock()
    expires = datetime.fromisoformat(row["expires_at"])
    if now > expires:
        return None, False
    slid = now + timedelta(days=TOKEN_TTL_DAYS)
    if (slid - expires).total_seconds() > SLIDE_MIN_GAIN_SECONDS:
        store.set_code_expiry(row["code"], slid.isoformat())
    return row["client_email"], bool(row["is_preview"])


def link_email_html(client_name: str, link: str, is_preview: bool) -> str:
    """The short email that carries the link. Plain, one button."""
    label = "[PREVIEW] " if is_preview else ""
    return (
        f"<p>{label}Hi {client_name},</p>"
        "<p>We sorted your contacts into clients, prospects and connectors. Every answer is "
        "already filled in. Please fix only what is wrong. It takes about four minutes a page "
        "and saves as you go.</p>"
        f'<p><a href="{link}">Open your contact review</a></p>'
    )
