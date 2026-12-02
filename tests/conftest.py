"""Small hand-built rosters so each rule can be checked exactly. No network anywhere."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from cleaning_game.adapters.mock import MockMailer, MockProfiles, MockSearch, MockSubtypeClassifier
from cleaning_game.app import create_app
from cleaning_game.game import Game
from cleaning_game.models import Contact, Position
from cleaning_game.store import Store

CLIENT = "founder@example.com"
OTHER = "other@example.com"
NOW = datetime(2026, 6, 10, 9, 0, tzinfo=timezone.utc)


def url(slug: str) -> str:
    return f"https://www.linkedin.com/in/{slug}"


def contact(slug: str, client: str = CLIENT, **kw) -> Contact:
    base = dict(pk=f"{url(slug)}_{client}", client_email=client,
                full_name=slug.replace("-", " ").title(), job_title="Producer", company="Acme",
                linkedin_url=url(slug), work_email=f"{slug.replace('-', '.')}@acme.example.com",
                last_interaction_date="2022-03-01", relationship_type="connector", tier="C",
                prior_score=50.0)
    base.update(kw)
    return Contact(**base)


class Clock:
    """Mutable clock for sliding-expiry tests."""

    def __init__(self, now: datetime = NOW):
        self.now = now

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def roster():
    return [
        contact("ana-lee", relationship_type="client", tier="A", job_changed=True,
                reactivation_quality="high", headshot_url="/a.svg"),
        contact("ben-ortiz", relationship_type="prospect", tier="B", headshot_url="/b.svg"),
        contact("cara-diaz", relationship_type="connector", tier="C", job_title="Freelance Editor"),
        contact("dev-shah", relationship_type="client", tier="D", email_status="not_found",
                intended_tier="A"),
        contact("eli-park", relationship_type="connector", tier="E", do_not_contact=True),
        contact("finn-hale", relationship_type="connector", tier="C",
                work_email="finn.hale@acme.example.com"),
        contact("gia-ross", client=OTHER, relationship_type="client", tier="A"),
    ]


@pytest.fixture
def world(roster):
    store = Store()
    store.add_contacts(roster)
    search = MockSearch({"finn.hale@acme.example.com": [
        url("finn-hale") + "/", url("pat-jones-colleague"), url("finn-hale-real"),
        url("finnhale-2"), url("finn-hale-4")]})
    profiles = MockProfiles({
        url("pat-jones-colleague"): {"full_name": "Pat Jones", "company": "Acme"},
        url("finn-hale-real"): {"full_name": "Finn Hale", "company": "Northwind",
                                "headline": "Head of Brand at Northwind",
                                "positions": [{"company": "Northwind", "title": "Head of Brand",
                                               "start": "2024-01", "end": ""},
                                              {"company": "Acme", "title": "Producer",
                                               "start": "2019-01", "end": "2023-12"}]},
        url("finnhale-2"): {"full_name": "Finn Hale", "company": "Contoso"},
        url("finn-hale-4"): {"full_name": "Finn Hale", "company": "Fabrikam"},
    })
    clock = Clock()
    game = Game(store, search, profiles, MockMailer(), MockSubtypeClassifier(), clock=clock)
    game.seed_verdicts(CLIENT)
    app = create_app(game, background=False, operator_secret="test-operator")
    return {"game": game, "store": store, "http": app.test_client(), "clock": clock,
            "search": search, "profiles": profiles}


@pytest.fixture
def token(world):
    code, _ = world["game"].send_link(CLIENT, "Jordan", preview=False)
    return code


def pos(company: str, title: str, start: str, end: str = "") -> Position:
    return Position(company=company, title=title, start=start, end=end)
