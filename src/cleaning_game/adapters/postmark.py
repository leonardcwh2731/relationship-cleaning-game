"""Postmark: sends the one-time-code link email.

Endpoint: POST https://api.postmarkapp.com/email with X-Postmark-Server-Token.
Billing model: per email sent.
"""

from __future__ import annotations

import json
import os
from typing import Optional

from .http import Transport, env_key, urllib_transport

ENDPOINT = "https://api.postmarkapp.com/email"


class PostmarkMailer:
    """Implements ``Mailer`` against Postmark."""

    def __init__(self, token: Optional[str] = None, sender: Optional[str] = None,
                 transport: Transport = urllib_transport):
        self._token = token or env_key("POSTMARK_SERVER_TOKEN")
        self._from = sender or os.environ.get("POSTMARK_FROM_EMAIL") or env_key(
            "POSTMARK_FROM_EMAIL")
        self._send = transport

    def send(self, to: str, subject: str, html: str, tag: str = "") -> str:
        """Send one email on the outbound stream; return Postmark's MessageID."""
        headers = {"X-Postmark-Server-Token": self._token, "Accept": "application/json",
                   "Content-Type": "application/json"}
        body = json.dumps({"From": self._from, "To": to, "Subject": subject, "HtmlBody": html,
                           "Tag": tag, "MessageStream": "outbound"}).encode()
        data = self._send("POST", ENDPOINT, headers, body) or {}
        return str(data.get("MessageID") or "")
