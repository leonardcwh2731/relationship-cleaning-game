"""Wire a Game from the sample fixtures. Mock adapters by default; real ones when
``CLEANING_GAME_LIVE=1`` and the keys in ``.env.example`` are set."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, Optional

from .adapters.mock import MockMailer, MockProfiles, MockSearch, MockSubtypeClassifier
from .game import Game
from .models import Contact
from .store import Store

DEMO_NOW = datetime(2026, 6, 10, 9, 0, tzinfo=timezone.utc)  # fixed so demo output is stable
SAMPLE_DIR = Path(__file__).resolve().parents[2] / "data" / "sample"


def load_json(name: str, data_dir: Path = SAMPLE_DIR) -> object:
    """Read one fixture file."""
    return json.loads((data_dir / name).read_text())


def build_game(db_path: str = ":memory:", data_dir: Path = SAMPLE_DIR,
               clock: Optional[Callable[[], datetime]] = None,
               base_url: str = "http://127.0.0.1:5050") -> Dict[str, object]:
    """Load the fixtures into a fresh store and return ``{game, client, mailer}``."""
    client = load_json("client.json", data_dir)
    contacts = [Contact.from_dict(d) for d in load_json("contacts.json", data_dir)]
    store = Store(db_path)
    store.add_contacts(contacts)

    if os.environ.get("CLEANING_GAME_LIVE") == "1":  # real tools, opt-in only
        from .adapters.anthropic_haiku import HaikuSubtypeClassifier
        from .adapters.postmark import PostmarkMailer
        from .adapters.rapidapi_linkedin import RapidAPILinkedIn
        from .adapters.serper import SerperSearch

        search, profiles = SerperSearch(), RapidAPILinkedIn()
        mailer, classifier = PostmarkMailer(), HaikuSubtypeClassifier()
    else:
        search = MockSearch(load_json("search_results.json", data_dir))
        profiles = MockProfiles(load_json("profiles.json", data_dir))
        mailer, classifier = MockMailer(), MockSubtypeClassifier()

    game = Game(store, search, profiles, mailer, classifier,
                clock=clock or (lambda: DEMO_NOW), base_url=base_url)
    game.seed_verdicts(client["client_email"])
    return {"game": game, "client": client, "mailer": mailer}
