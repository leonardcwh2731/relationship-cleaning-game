"""Play one full review session through the HTTP API, headless, and print what changed.

    python examples/simulate_session.py

A scripted "founder" keeps most pre-filled answers and fixes a few: re-types some contacts,
marks some Important or Do not contact, and flags three wrong LinkedIn matches (swaps two,
leaves one). Page times are simulated to show the paced clock. Mock adapters only.
"""

from __future__ import annotations

import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cleaning_game.app import create_app  # noqa: E402
from cleaning_game.bootstrap import build_game, load_json  # noqa: E402
from cleaning_game.pacing import PageBudget, format_clock  # noqa: E402
from cleaning_game.queue import page_bounds, page_count  # noqa: E402

SIMULATED_SECONDS = [0, 258, 205, 251, 190, 120]   # page 0 is untimed


def main() -> None:
    built = build_game()
    game, client = built["game"], built["client"]
    ce = client["client_email"]
    before = {c.pk: c for c in game.store.contacts(ce)}
    http = create_app(game, background=False).test_client()

    _, link = game.send_link(ce, client["client_name"], preview=False)
    token = link.split("token=")[1]
    q = http.get(f"/api/queue?token={token}").get_json()
    rows, p1 = q["contacts"], q["page1_size"]
    pages = page_count(len(rows), p1)
    flaggable = set(load_json("search_results.json"))
    budget = PageBudget(total_pages=pages)
    actions: Counter = Counter()
    wrong_flagged = 0

    def post(path: str, **body):
        return http.post(path, json={"token": token, **body}).get_json()

    print(f"Session: {len(rows)} contacts over {pages} pages\n")
    print("page  shown clock  time spent")
    for page in range(pages):
        start, end = page_bounds(page, len(rows), p1)
        clock = "untimed" if page == 0 else format_clock(budget.allotment(page))
        for i, r in enumerate(rows[start:end], start):
            if i % 9 == 0 and r["relationship_type"] == "connector":
                post("/api/verdict", pk=r["pk"], relationship_type="prospect")
                actions["re-typed connector -> prospect"] += 1
            elif i % 13 == 0 and r["relationship_type"] == "prospect":
                post("/api/verdict", pk=r["pk"], relationship_type="client")
                actions["re-typed prospect -> client"] += 1
            elif i % 17 == 0:
                post("/api/verdict", pk=r["pk"], suggestion="important")
                actions["marked Important"] += 1
            elif i % 41 == 0:
                post("/api/verdict", pk=r["pk"], suggestion="do_not_contact")
                actions["marked Do not contact"] += 1
            elif wrong_flagged < 3 and page > 0 and r["last_email"].lower() in flaggable:
                wrong_flagged += 1
                post("/api/verdict", pk=r["pk"], suggestion="wrong_linkedin")
                cands = post("/api/wrong-linkedin", pk=r["pk"])["candidates"]
                if wrong_flagged < 3 and cands:
                    new = post("/api/swap", pk=r["pk"], new_linkedin_url=cands[0]["linkedin_url"])
                    rows[i] = new["contact"]
                    actions["wrong LinkedIn, swapped in place"] += 1
                else:
                    actions["wrong LinkedIn, no replacement"] += 1
        spent = SIMULATED_SECONDS[page % len(SIMULATED_SECONDS)]
        budget.leave(page, spent)
        post("/api/page-time", page=page, seconds=spent)
        post("/api/apply-page", pks=[r["pk"] for r in rows[start:end]])
        print(f"{page + 1:>4}  {clock:>11}  {format_clock(spent) if page else '-':>10}")

    print("\nWhat the founder changed:")
    for k, v in actions.most_common():
        print(f"  {v:>3}  {k}")

    status = post("/api/submit")["status"]
    for _ in range(100):
        sub = http.get(f"/api/submit-status?token={token}").get_json()["submission"]
        if sub and sub["status"] != "running":
            break
        time.sleep(0.05)
    print(f"\nSubmit: {status} -> {sub['status']}  (connector sub-types by mock Claude Haiku: "
          f"{game.classifier.calls} calls, once, on Submit)")

    after = game.store.contacts(ce)
    t0 = Counter(c.tier for c in before.values())
    t1 = Counter(c.tier for c in after)
    print("\nTier   before  after")
    for t in "ABCDE":
        print(f"  {t}    {t0[t]:>6}  {t1[t]:>5}")
    ranked = sorted((c for c in after if c.rank), key=lambda c: c.rank)
    print(f"\nGlobal rank: 1..{len(ranked)}, gapless, A -> B -> C; D/E unranked. Top 5:")
    for c in ranked[:5]:
        star = " (Important)" if c.important else ""
        print(f"  #{c.rank:<3} {c.tier}  {c.full_name}{star}")
    subs = Counter(c.sub_relationship_type for c in after if c.relationship_type == "connector")
    print("Connector sub-types: " + ", ".join(f"{k}={v}" for k, v in subs.most_common()))

    # Operator preview: plays in a sandbox and never touches the main table.
    snap = {c.pk: c.to_dict() for c in game.store.contacts(ce)}
    _, plink = game.send_link(ce, client["client_name"], preview=True)
    ptoken = plink.split("token=")[1]
    pq = http.get(f"/api/queue?token={ptoken}").get_json()
    first = pq["contacts"][0]["pk"]
    http.post("/api/verdict", json={"token": ptoken, "pk": first, "suggestion": "do_not_contact"})
    pstatus = http.post("/api/submit", json={"token": ptoken}).get_json()["status"]
    untouched = snap == {c.pk: c.to_dict() for c in game.store.contacts(ce)}
    game.reset_preview(ce)
    print(f"\nOperator preview: submit {pstatus}; main table unchanged: {untouched}; "
          f"sandbox rows after reset: {len(game.store.contacts(ce, sandbox=True))}")


if __name__ == "__main__":
    main()
