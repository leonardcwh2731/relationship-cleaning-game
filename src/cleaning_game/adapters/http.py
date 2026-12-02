"""A tiny injectable HTTP transport so real adapters can be tested without the network."""

from __future__ import annotations

import json
import os
import urllib.request
from typing import Any, Callable, Dict, Optional

Transport = Callable[[str, str, Dict[str, str], Optional[bytes]], Any]


def urllib_transport(method: str, url: str, headers: Dict[str, str],
                     body: Optional[bytes] = None) -> Any:
    """Send one request with the standard library and return the decoded JSON body."""
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 - https endpoints only
        return json.loads(resp.read().decode() or "null")


def env_key(name: str) -> str:
    """Read a required key from the environment with a clear error."""
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} is not set; use the mock adapter or set it in .env")
    return value
