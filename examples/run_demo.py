"""Start the review game on the synthetic roster and print the link.

    python examples/run_demo.py             # serve on http://127.0.0.1:5050
    python examples/run_demo.py --no-serve  # print the summary only (used in CI)

Mock adapters only: no keys, no network.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cleaning_game.app import create_app  # noqa: E402
from cleaning_game.bootstrap import build_game  # noqa: E402
from cleaning_game.queue import page_count  # noqa: E402

PORT = 5050
OPERATOR_SECRET = "local-demo-only"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-serve", action="store_true", help="print the summary and exit")
    args = ap.parse_args()

    built = build_game(base_url=f"http://127.0.0.1:{PORT}")
    game, client, mailer = built["game"], built["client"], built["mailer"]
    ce = client["client_email"]
    contacts = game.store.contacts(ce)
    q = game.queue(ce, preview=False)
    rows = q["contacts"]

    print(f"Synthetic roster for one {client['archetype']}: {len(contacts)} contacts")
    tiers = Counter(c.tier for c in contacts)
    print("Pre-game AI tiers: " + "  ".join(f"{t}={tiers[t]}" for t in "ABCDE"))
    pages = page_count(len(rows), q["page1_size"])
    print(f"Pages: 1 untimed test page of {q['page1_size']}, then {pages - 1} pages of up to 100"
          f" (~4:00 each)\n")

    print("Page 1, the test page (best digest candidates first):")
    by_pk = {c.pk: c for c in contacts}
    for i, r in enumerate(rows[: q["page1_size"]], 1):
        c = by_pk[r["pk"]]
        why = ", ".join(x for x in (
            "job change" if c.job_changed else "",
            f"reactivation {c.reactivation_quality}",
            "billed before" if c.has_billing_relationship else "",
            "headshot" if c.headshot_url else "no photo") if x)
        print(f"  {i:>2}. {r['name']:<22} {r['role'][:38]:<38} [{r['relationship_type']}] {why}")

    sample = next(r for r in rows if r["prev"])
    print("\nOne row as the client sees it:")
    print(f"  {sample['name']}  |  {sample['role']}")
    print(f"  {sample['prev']}")
    print(f"  {sample['last_email']} · {sample['last_contacted']}")
    print(f"  Pre-highlighted: {sample['relationship_type']}   "
          "[Client] [Prospect] [Connector]   [Important] [Do not contact] [Wrong LinkedIn]")

    _, link = game.send_link(ce, client["client_name"], preview=False)
    _, preview_link = game.send_link(ce, client["client_name"], preview=True)
    print(f"\nEmails sent (mock Postmark): {len(mailer.outbox)}")
    print(f"Client link:   {link}")
    print(f"Preview link:  {preview_link}   (sandbox; Submit is acknowledged, never applied)")

    if args.no_serve:
        return
    app = create_app(game, operator_secret=OPERATOR_SECRET)
    print(f"\nServing on http://127.0.0.1:{PORT}  (Ctrl+C to stop). Open the client link above.")
    app.run(host="127.0.0.1", port=PORT, debug=False)


if __name__ == "__main__":
    main()
