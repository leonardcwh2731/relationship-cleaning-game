"""The game service: every operation the web routes call, scoped to one client.

Two save weights, on purpose:
  * ``apply_page`` (on Next) is LIGHT: it writes only the client's direct answers for that
    page. No LLM, no ranking, so paging stays instant.
  * ``finalize`` (on Submit) is HEAVY and runs once, in the background, under a per-client
    lock: wrong-LinkedIn rows become do-not-contact, connectors get a sub-type from the
    LLM, and the whole roster gets one gapless rank A -> B -> C. Rank is global, so it can
    only be computed once every page is in.

``is_preview=True`` (an operator preview link) routes every read and write to the sandbox
tables. A preview Submit is acknowledged and never applied.
"""

from __future__ import annotations

import json
import threading
from collections import Counter
from datetime import date, datetime
from typing import Callable, Dict, List, Optional, Tuple

from . import access
from .interfaces import Mailer, ProfileSource, SubtypeClassifier, WebSearch
from .models import RELATIONSHIP_TYPES, SUGGESTIONS, Contact, Verdict
from .queue import card, order_queue, page1_picks
from .store import Store
from .tiers import assign_global_rank, tier_for, with_reachability
from .wrong_linkedin import canonical_url, find_candidates

OPERATOR_EMAIL = "operator@example.com"


class GameError(Exception):
    """A request the game refuses (bad input, not the client's contact, ...)."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


class Game:
    """All game operations. External tools are injected (mocks by default in the demo)."""

    def __init__(self, store: Store, search: WebSearch, profiles: ProfileSource,
                 mailer: Mailer, classifier: SubtypeClassifier,
                 clock: Callable[[], datetime] = access.utcnow,
                 base_url: str = "http://127.0.0.1:5050") -> None:
        self.store = store
        self.search = search
        self.profiles = profiles
        self.mailer = mailer
        self.classifier = classifier
        self.clock = clock
        self.base_url = base_url.rstrip("/")
        self._locks: Dict[str, threading.Lock] = {}
        self._locks_guard = threading.Lock()

    # -- helpers --------------------------------------------------------------------------
    def _now(self) -> str:
        return self.clock().isoformat()

    def _today(self) -> date:
        return self.clock().date()

    def _owned(self, client_email: str, pk: str, preview: bool) -> Contact:
        if not pk.endswith(f"_{client_email}"):
            raise GameError("contact not owned by this client", 403)
        c = self.store.get_contact(client_email, pk, sandbox=preview)
        if not c:
            raise GameError("unknown contact", 404)
        return c

    def _lock_for(self, client_email: str) -> threading.Lock:
        with self._locks_guard:
            return self._locks.setdefault(client_email, threading.Lock())

    # -- pre-fill and links ---------------------------------------------------------------
    def seed_verdicts(self, client_email: str, preview: bool = False) -> int:
        """Pre-fill a verdict for every contact from the pre-game AI tiering.

        Sets ``seeded_at`` but not ``reviewed_at``, so "the AI said so" and "the client said
        so" stay distinguishable. Existing verdicts are never overwritten.
        """
        have = self.store.verdicts(client_email, preview)
        n = 0
        for c in self.store.contacts(client_email, sandbox=preview):
            if c.pk in have:
                continue
            sugg = "do_not_contact" if c.do_not_contact else ""
            self.store.upsert_verdict(Verdict(
                client_email=client_email, pk=c.pk, relationship_type=c.relationship_type,
                suggestion=sugg, tier_override=tier_for(c.relationship_type, sugg) or "",
                is_preview=preview, seeded_at=self._now()))
            n += 1
        return n

    def send_link(self, client_email: str, client_name: str, preview: bool) -> Tuple[str, str]:
        """Issue a code and email the link. A preview goes to the operator and snapshots
        the contacts into the sandbox first. Returns ``(code, link)``."""
        if preview:
            self.store.snapshot_to_sandbox(client_email)
            self.seed_verdicts(client_email, preview=True)
        code = access.issue_code(self.store, client_email, is_preview=preview, clock=self.clock)
        link = f"{self.base_url}/game?token={code}"
        to = OPERATOR_EMAIL if preview else client_email
        subject = ("[PREVIEW] " if preview else "") + "Your contact review is ready"
        self.mailer.send(to, subject, access.link_email_html(client_name, link, preview),
                         tag="cleaning-game")
        return code, link

    def reset_preview(self, client_email: str) -> None:
        """Wipe the preview sandbox, preview verdicts and preview codes."""
        self.store.reset_preview(client_email)

    # -- the queue ------------------------------------------------------------------------
    def queue(self, client_email: str, preview: bool) -> Dict[str, object]:
        """Every contact as a row card, page-1 picks first, plus the page-1 size."""
        contacts = self.store.contacts(client_email, sandbox=preview)
        verdicts = self.store.verdicts(client_email, preview)
        today = self._today()
        picks = page1_picks(contacts, today, verdicts=verdicts)
        ordered = order_queue(contacts, picks)
        return {
            "page1_size": len(picks),
            "contacts": [card(c, verdicts.get(c.pk), today) for c in ordered],
        }

    # -- answers --------------------------------------------------------------------------
    def set_verdict(self, client_email: str, preview: bool, pk: str, *,
                    relationship_type: Optional[str] = None,
                    suggestion: Optional[str] = None) -> Verdict:
        """Record one answer. The three suggestions are one mutually exclusive field, so
        picking one clears the others; an empty string clears it. Any edit re-opens an
        already-applied row so Submit re-applies it."""
        self._owned(client_email, pk, preview)
        v = self.store.verdicts(client_email, preview).get(pk) or Verdict(
            client_email=client_email, pk=pk, is_preview=preview)
        if relationship_type is not None:
            if relationship_type not in RELATIONSHIP_TYPES:
                raise GameError("relationship_type must be client, prospect or connector")
            v.relationship_type = relationship_type
        if suggestion is not None:
            if suggestion not in SUGGESTIONS and suggestion != "":
                raise GameError("unknown suggestion")
            v.suggestion = suggestion
            v.wrong_linkedin_blank = suggestion == "wrong_linkedin"
        v.tier_override = tier_for(v.relationship_type, v.suggestion) or ""
        v.reviewed_at = self._now()
        v.applied_at = ""
        self.store.upsert_verdict(v)
        return v

    def record_page_time(self, client_email: str, preview: bool, page: int,
                         seconds: float) -> None:
        """Store time spent on a page (pauses already excluded by the page)."""
        self.store.record_page_time(client_email, int(page), max(0.0, float(seconds)), preview)

    # -- light apply ----------------------------------------------------------------------
    def _write_direct(self, c: Contact, v: Verdict) -> None:
        if v.relationship_type:
            c.relationship_type = v.relationship_type
        c.do_not_contact = v.suggestion == "do_not_contact"  # the verdict is authoritative
        c.important = v.suggestion == "important"
        c.tier, c.intended_tier = with_reachability(
            tier_for(c.relationship_type, "do_not_contact" if c.do_not_contact else ""),
            c.email_status)

    def apply_page(self, client_email: str, preview: bool, pks: List[str]) -> int:
        """LIGHT save on Next: the page's direct answers only. No LLM, no rank, no
        wrong-LinkedIn resolution. A preview is a no-op. Returns rows written."""
        if preview:
            return 0
        verdicts = self.store.verdicts(client_email)
        n = 0
        for pk in pks:
            v = verdicts.get(pk)
            c = self.store.get_contact(client_email, pk)
            if not v or not c or not pk.endswith(f"_{client_email}"):
                continue
            self._write_direct(c, v)
            self.store.put_contact(c)
            v.applied_at = self._now()
            self.store.upsert_verdict(v)
            n += 1
        return n

    # -- wrong LinkedIn -------------------------------------------------------------------
    def candidates(self, client_email: str, preview: bool, pk: str) -> Dict[str, object]:
        """Up to three alternative profiles for a flagged row (no writes)."""
        c = self._owned(client_email, pk, preview)
        found = find_candidates(self.search, self.profiles, full_name=c.full_name,
                                last_email=c.work_email, current_url=c.linkedin_url)
        return {"current_url": c.linkedin_url, "candidates": [
            {"linkedin_url": x.linkedin_url, "name": x.full_name, "headline": x.headline,
             "company": x.company, "headshot": x.headshot_url} for x in found]}

    def swap(self, client_email: str, preview: bool, pk: str, new_url: str) -> Dict[str, object]:
        """Replace a wrong-person row with the chosen (or pasted) profile, in place.

        The new person is enriched, carries the old work email and inbox history (the same
        conversations belong to them), and starts as a FRESH card: no verdict is carried, so
        the client picks again. In preview the swap happens inside the sandbox only.
        """
        old = self._owned(client_email, pk, preview)
        url = canonical_url(new_url)
        if not url:
            raise GameError("not a LinkedIn profile URL")
        new_pk = f"{url}_{client_email}"
        if new_pk == pk:
            raise GameError("that is the profile already on the card")
        if self.store.get_contact(client_email, new_pk, sandbox=preview):
            raise GameError("that profile is already in your contacts", 409)
        prof = self.profiles.get_profile(url)
        if not prof:
            raise GameError("could not read that profile", 422)
        current = next((p for p in prof.positions if not p.end), None)
        new = Contact.from_dict({
            **old.to_dict(), "pk": new_pk, "linkedin_url": url, "full_name": prof.full_name,
            "job_title": current.title if current else prof.headline,
            "company": prof.company, "headshot_url": prof.headshot_url,
            "current_start": current.start if current else "",
            "past_positions": [p for p in prof.positions if p.end],
            "job_changed": False, "important": False, "rank": None,
        })
        self.store.put_contact(new, sandbox=preview)
        self.store.delete_contact(client_email, pk, sandbox=preview)
        self.store.delete_verdict(client_email, pk, preview)
        self.store.record_swap(client_email, pk, new_pk, old.linkedin_url, preview, self._now())
        return card(new, None, self._today())

    # -- submit ---------------------------------------------------------------------------
    def submit(self, client_email: str, preview: bool) -> Tuple[str, Optional[threading.Thread]]:
        """Start the heavy apply in the background. Returns ``(status, thread)``.

        A preview Submit is only acknowledged. A second Submit while one is running is
        refused rather than ranking twice.
        """
        if preview:
            self.store.set_submission(client_email, True, "acknowledged", "", self._now())
            return "acknowledged", None
        lock = self._lock_for(client_email)
        if not lock.acquire(blocking=False):
            return "already_running", None
        self.store.set_submission(client_email, False, "running", "", self._now())
        self.mailer.send(OPERATOR_EMAIL, "Client finished their contact review",
                         f"<p>{client_email} submitted.</p>", tag="cleaning-game")

        def work() -> None:
            try:
                summary = self.finalize(client_email)
                self.store.set_submission(client_email, False, "done", json.dumps(summary),
                                          self._now())
            except Exception as exc:  # noqa: BLE001 - surface any failure as a status
                self.store.set_submission(client_email, False, "failed", str(exc), self._now())
            finally:
                lock.release()

        t = threading.Thread(target=work, daemon=True)
        t.start()
        return "running", t

    def finalize(self, client_email: str) -> Dict[str, object]:
        """The heavy apply. Call through :meth:`submit` (it holds the lock)."""
        verdicts = self.store.verdicts(client_email)
        contacts = self.store.contacts(client_email)
        llm_calls = 0
        for c in contacts:
            v = verdicts.get(c.pk)
            before = c.relationship_type
            if v:
                self._write_direct(c, v)
                if v.wrong_linkedin_blank:   # flagged wrong, no replacement picked
                    c.do_not_contact, c.important = True, False
                    c.tier, c.intended_tier = "E", ""
            if c.relationship_type == "connector" and (
                    not c.sub_relationship_type or before != "connector"):
                c.sub_relationship_type = self.classifier.classify(c.job_title, c.company,
                                                                   c.narrative)
                llm_calls += 1
            elif c.relationship_type != "connector":
                c.sub_relationship_type = ""
        assign_global_rank(contacts)
        for c in contacts:
            self.store.put_contact(c)
        now = self._now()
        for v in verdicts.values():
            v.applied_at = now
            self.store.upsert_verdict(v)
        tiers = Counter(c.tier or "-" for c in contacts)
        return {"tiers": dict(sorted(tiers.items())), "llm_calls": llm_calls,
                "ranked": sum(1 for c in contacts if c.rank)}
