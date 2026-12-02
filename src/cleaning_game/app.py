"""Flask app: the list page plus a small JSON API. Every client route resolves the client
from the emailed one-time code; nothing trusts a client id sent by the browser."""

from __future__ import annotations

import hashlib
import hmac
import os
import threading
from pathlib import Path
from typing import Callable, Tuple

from flask import Flask, Response, jsonify, request, send_from_directory

from . import access
from .game import Game, GameError

STATIC = Path(__file__).parent / "static"
_PALETTE = ("#3b6ea5", "#5a8f5a", "#a5673b", "#7a5aa5", "#a53b5f", "#3b9aa5")


def _avatar_svg(name: str) -> str:
    initials = "".join(w[0] for w in name.replace("-", " ").split()[:2]).upper() or "?"
    color = _PALETTE[int(hashlib.sha1(name.encode()).hexdigest(), 16) % len(_PALETTE)]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128">'
            f'<rect width="128" height="128" rx="64" fill="{color}"/>'
            f'<text x="64" y="78" font-family="Arial" font-size="44" fill="#fff" '
            f'text-anchor="middle">{initials}</text></svg>')


def create_app(game: Game, *, background: bool = True,
               operator_secret: str = "") -> Flask:
    """Build the app. ``background=False`` makes page saves synchronous (tests)."""
    app = Flask(__name__, static_folder=str(STATIC), static_url_path="/static")
    secret = operator_secret or os.environ.get("GAME_OPERATOR_SECRET", "")

    def resolve() -> Tuple[str, bool]:
        token = request.args.get("token") or (request.get_json(silent=True) or {}).get("token")
        client, preview = access.resolve_code(game.store, token or "", clock=game.clock)
        if not client:
            raise GameError("invalid or expired link", 401)
        return client, preview

    def body() -> dict:
        return request.get_json(silent=True) or {}

    def run(fn: Callable[[], None]) -> None:
        if background:
            threading.Thread(target=fn, daemon=True).start()
        else:
            fn()

    @app.errorhandler(GameError)
    def _game_error(err: GameError):
        return jsonify({"ok": False, "error": str(err)}), err.status

    @app.get("/")
    def index():
        return Response("Open the link from your email (/game?token=...).", mimetype="text/plain")

    @app.get("/game")
    def page():
        return send_from_directory(STATIC, "game.html")

    @app.get("/avatar/<name>.svg")
    def avatar(name: str):
        return Response(_avatar_svg(name), mimetype="image/svg+xml")

    @app.get("/api/queue")
    def queue():
        client, preview = resolve()
        return jsonify({"ok": True, "preview": preview, **game.queue(client, preview)})

    @app.post("/api/verdict")
    def verdict():
        client, preview = resolve()
        b = body()
        v = game.set_verdict(client, preview, b.get("pk", ""),
                             relationship_type=b.get("relationship_type"),
                             suggestion=b.get("suggestion"))
        return jsonify({"ok": True, "tier": v.tier_override, "suggestion": v.suggestion,
                        "relationship_type": v.relationship_type})

    @app.post("/api/apply-page")
    def apply_page():
        client, preview = resolve()
        pks = [str(p) for p in body().get("pks") or []]
        run(lambda: game.apply_page(client, preview, pks))
        return jsonify({"ok": True, "queued": len(pks)}), 202

    @app.post("/api/page-time")
    def page_time():
        client, preview = resolve()
        b = body()
        game.record_page_time(client, preview, int(b.get("page", 0)), float(b.get("seconds", 0)))
        return jsonify({"ok": True})

    @app.post("/api/wrong-linkedin")
    def wrong_linkedin():
        client, preview = resolve()
        return jsonify({"ok": True, **game.candidates(client, preview, body().get("pk", ""))})

    @app.post("/api/swap")
    def swap():
        client, preview = resolve()
        b = body()
        return jsonify({"ok": True, "contact": game.swap(client, preview, b.get("pk", ""),
                                                         b.get("new_linkedin_url", ""))})

    @app.post("/api/submit")
    def submit():
        client, preview = resolve()
        status, _ = game.submit(client, preview)
        return jsonify({"ok": status != "already_running", "status": status}), 202

    @app.get("/api/submit-status")
    def submit_status():
        client, preview = resolve()
        return jsonify({"ok": True, "submission": game.store.submission(client, preview)})

    def operator_ok() -> bool:
        given = request.headers.get("X-Operator-Secret", "")
        return bool(secret) and hmac.compare_digest(given, secret)

    @app.post("/operator/send-link")
    def send_link():
        if not operator_ok():
            return jsonify({"ok": False, "error": "forbidden"}), 403
        b = body()
        code, link = game.send_link(b.get("client_email", ""), b.get("client_name", ""),
                                    bool(b.get("preview")))
        return jsonify({"ok": True, "link": link})

    @app.post("/operator/reset-preview")
    def reset_preview():
        if not operator_ok():
            return jsonify({"ok": False, "error": "forbidden"}), 403
        game.reset_preview(body().get("client_email", ""))
        return jsonify({"ok": True})

    return app
