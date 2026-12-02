"""SQLite storage. Production ran on Supabase Postgres; the table split is the same.

Tables:
  contacts          the main contact table (the pipeline's view; written only by apply)
  sandbox_contacts  the operator-preview snapshot; preview reads/writes go here only
  verdicts          the client's answers, one row per (client, pk, is_preview)
  access_codes      one-time numeric code -> client + expiry + is_preview
  page_timing       seconds spent per page (pauses excluded), for tuning the clock
  swaps             audit of wrong-LinkedIn swaps
  submissions       Submit status per client
"""

from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import asdict
from typing import Dict, List, Optional

from .models import Contact, Verdict

_SCHEMA = """
CREATE TABLE IF NOT EXISTS contacts (
  pk TEXT PRIMARY KEY, client_email TEXT NOT NULL, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sandbox_contacts (
  pk TEXT PRIMARY KEY, client_email TEXT NOT NULL, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS verdicts (
  client_email TEXT NOT NULL, pk TEXT NOT NULL, is_preview INTEGER NOT NULL,
  relationship_type TEXT, suggestion TEXT, wrong_linkedin_blank INTEGER DEFAULT 0,
  tier_override TEXT, seeded_at TEXT, reviewed_at TEXT, applied_at TEXT,
  PRIMARY KEY (client_email, pk, is_preview));
CREATE TABLE IF NOT EXISTS access_codes (
  code TEXT PRIMARY KEY, client_email TEXT NOT NULL, expires_at TEXT NOT NULL,
  is_preview INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS page_timing (
  client_email TEXT NOT NULL, page INTEGER NOT NULL, seconds REAL NOT NULL,
  is_preview INTEGER NOT NULL, PRIMARY KEY (client_email, page, is_preview));
CREATE TABLE IF NOT EXISTS swaps (
  id INTEGER PRIMARY KEY AUTOINCREMENT, client_email TEXT, old_pk TEXT, new_pk TEXT,
  old_linkedin_url TEXT, is_preview INTEGER, at TEXT);
CREATE TABLE IF NOT EXISTS submissions (
  client_email TEXT NOT NULL, is_preview INTEGER NOT NULL, status TEXT, detail TEXT,
  submitted_at TEXT, PRIMARY KEY (client_email, is_preview));
"""


class Store:
    """Thread-safe SQLite store. ``sandbox=True`` routes contact reads/writes to the sandbox."""

    def __init__(self, path: str = ":memory:") -> None:
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        with self._lock:
            self._db.executescript(_SCHEMA)

    # -- contacts -------------------------------------------------------------------------
    @staticmethod
    def _table(sandbox: bool) -> str:
        return "sandbox_contacts" if sandbox else "contacts"

    def put_contact(self, c: Contact, sandbox: bool = False) -> None:
        """Insert or replace one contact."""
        with self._lock:
            self._db.execute(
                f"INSERT OR REPLACE INTO {self._table(sandbox)} VALUES (?,?,?)",
                (c.pk, c.client_email, json.dumps(c.to_dict())))
            self._db.commit()

    def add_contacts(self, contacts: List[Contact], sandbox: bool = False) -> None:
        """Bulk insert."""
        with self._lock:
            self._db.executemany(
                f"INSERT OR REPLACE INTO {self._table(sandbox)} VALUES (?,?,?)",
                [(c.pk, c.client_email, json.dumps(c.to_dict())) for c in contacts])
            self._db.commit()

    def contacts(self, client_email: str, sandbox: bool = False) -> List[Contact]:
        """All contacts for one client. No row cap (rosters run to thousands)."""
        with self._lock:
            rows = self._db.execute(
                f"SELECT data FROM {self._table(sandbox)} WHERE client_email=? ORDER BY pk",
                (client_email,)).fetchall()
        return [Contact.from_dict(json.loads(r["data"])) for r in rows]

    def get_contact(self, client_email: str, pk: str, sandbox: bool = False) -> Optional[Contact]:
        """One contact, scoped to the client."""
        with self._lock:
            row = self._db.execute(
                f"SELECT data FROM {self._table(sandbox)} WHERE client_email=? AND pk=?",
                (client_email, pk)).fetchone()
        return Contact.from_dict(json.loads(row["data"])) if row else None

    def delete_contact(self, client_email: str, pk: str, sandbox: bool = False) -> None:
        """Remove one contact row."""
        with self._lock:
            self._db.execute(f"DELETE FROM {self._table(sandbox)} WHERE client_email=? AND pk=?",
                             (client_email, pk))
            self._db.commit()

    def snapshot_to_sandbox(self, client_email: str) -> int:
        """Copy every main contact for the client into a fresh sandbox. Returns the count."""
        with self._lock:
            self._db.execute("DELETE FROM sandbox_contacts WHERE client_email=?", (client_email,))
            self._db.execute(
                "INSERT INTO sandbox_contacts SELECT pk, client_email, data FROM contacts "
                "WHERE client_email=?", (client_email,))
            self._db.commit()
            return self._db.execute("SELECT COUNT(*) FROM sandbox_contacts WHERE client_email=?",
                                    (client_email,)).fetchone()[0]

    # -- verdicts -------------------------------------------------------------------------
    def upsert_verdict(self, v: Verdict) -> None:
        """Write one verdict row."""
        d = asdict(v)
        with self._lock:
            self._db.execute(
                "INSERT OR REPLACE INTO verdicts VALUES (?,?,?,?,?,?,?,?,?,?)",
                (d["client_email"], d["pk"], int(d["is_preview"]), d["relationship_type"],
                 d["suggestion"], int(d["wrong_linkedin_blank"]), d["tier_override"],
                 d["seeded_at"], d["reviewed_at"], d["applied_at"]))
            self._db.commit()

    def verdicts(self, client_email: str, preview: bool = False) -> Dict[str, Verdict]:
        """All verdicts for a client in one mode, keyed by pk."""
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM verdicts WHERE client_email=? AND is_preview=?",
                (client_email, int(preview))).fetchall()
        out = {}
        for r in rows:
            out[r["pk"]] = Verdict(
                client_email=r["client_email"], pk=r["pk"], is_preview=bool(r["is_preview"]),
                relationship_type=r["relationship_type"] or "", suggestion=r["suggestion"] or "",
                wrong_linkedin_blank=bool(r["wrong_linkedin_blank"]),
                tier_override=r["tier_override"] or "", seeded_at=r["seeded_at"] or "",
                reviewed_at=r["reviewed_at"] or "", applied_at=r["applied_at"] or "")
        return out

    def delete_verdict(self, client_email: str, pk: str, preview: bool = False) -> None:
        """Drop one verdict row."""
        with self._lock:
            self._db.execute("DELETE FROM verdicts WHERE client_email=? AND pk=? AND is_preview=?",
                             (client_email, pk, int(preview)))
            self._db.commit()

    # -- access codes ---------------------------------------------------------------------
    def put_code(self, code: str, client_email: str, expires_at: str, is_preview: bool) -> None:
        """Store a one-time code."""
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO access_codes VALUES (?,?,?,?)",
                             (code, client_email, expires_at, int(is_preview)))
            self._db.commit()

    def get_code(self, code: str) -> Optional[dict]:
        """Look up a code."""
        with self._lock:
            row = self._db.execute("SELECT * FROM access_codes WHERE code=?", (code,)).fetchone()
        return dict(row) if row else None

    def set_code_expiry(self, code: str, expires_at: str) -> None:
        """Slide a code's expiry forward."""
        with self._lock:
            self._db.execute("UPDATE access_codes SET expires_at=? WHERE code=?",
                             (expires_at, code))
            self._db.commit()

    # -- timing, swaps, submissions -------------------------------------------------------
    def record_page_time(self, client_email: str, page: int, seconds: float,
                         is_preview: bool) -> None:
        """Upsert seconds spent on one page."""
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO page_timing VALUES (?,?,?,?)",
                             (client_email, page, float(seconds), int(is_preview)))
            self._db.commit()

    def page_times(self, client_email: str, is_preview: bool = False) -> Dict[int, float]:
        """Recorded seconds per page."""
        with self._lock:
            rows = self._db.execute(
                "SELECT page, seconds FROM page_timing WHERE client_email=? AND is_preview=?",
                (client_email, int(is_preview))).fetchall()
        return {r["page"]: r["seconds"] for r in rows}

    def record_swap(self, client_email: str, old_pk: str, new_pk: str, old_url: str,
                    is_preview: bool, at: str) -> None:
        """Audit one swap."""
        with self._lock:
            self._db.execute("INSERT INTO swaps (client_email, old_pk, new_pk, old_linkedin_url,"
                             " is_preview, at) VALUES (?,?,?,?,?,?)",
                             (client_email, old_pk, new_pk, old_url, int(is_preview), at))
            self._db.commit()

    def set_submission(self, client_email: str, is_preview: bool, status: str,
                       detail: str = "", submitted_at: str = "") -> None:
        """Record Submit progress."""
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO submissions VALUES (?,?,?,?,?)",
                             (client_email, int(is_preview), status, detail, submitted_at))
            self._db.commit()

    def submission(self, client_email: str, is_preview: bool = False) -> Optional[dict]:
        """Current Submit status, if any."""
        with self._lock:
            row = self._db.execute(
                "SELECT * FROM submissions WHERE client_email=? AND is_preview=?",
                (client_email, int(is_preview))).fetchone()
        return dict(row) if row else None

    def reset_preview(self, client_email: str) -> None:
        """Wipe everything the operator preview created. The main tables are untouched."""
        with self._lock:
            for sql in (
                "DELETE FROM sandbox_contacts WHERE client_email=?",
                "DELETE FROM verdicts WHERE client_email=? AND is_preview=1",
                "DELETE FROM access_codes WHERE client_email=? AND is_preview=1",
                "DELETE FROM page_timing WHERE client_email=? AND is_preview=1",
                "DELETE FROM swaps WHERE client_email=? AND is_preview=1",
                "DELETE FROM submissions WHERE client_email=? AND is_preview=1",
            ):
                self._db.execute(sql, (client_email,))
            self._db.commit()
