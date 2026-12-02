# Relationship Cleaning Game: a founder corrects thousands of AI-tiered contacts at four minutes a page

> Part of Relationship Digest, a system I built and run in production for B2B creative agencies. See the [hub repo](https://github.com/leonardcwh2731/relationship-digest).

## The problem

After onboarding, an AI has tiered 2,000 to 3,000 contacts from an agency founder's inbox. It is
mostly right, but only the founder knows who was really a client, a prospect or just a connector,
who they never want to contact again, and which LinkedIn matches are the wrong person. Asking a
busy founder to review thousands of rows in a spreadsheet fails: they stop after about fifty, and
the wrong answers stay in the roster that drives every digest.

## What this does

- **Pre-fills every answer** from the AI's tiering, so the founder only taps where it is wrong.
- **Opens with a 10-contact test page** of the best digest candidates, then pages of 100 with
  headshots first, each row showing the last email, when it was sent, and the role the person
  held at the time.
- **Paces each page** with a floating four-minute clock drawn from a shared budget, with a pause
  button and no total ever shown.
- **Fixes wrong LinkedIn matches inline**: up to three same-name candidates from a search on the
  last-contacted email, or a pasted URL, swapped into the row as a fresh card.
- **Saves lightly on every page and does the heavy work once** on Submit: sub-types, wrong-match
  resolution and one gapless rank across Tier A, B and C.

![A review page with the clock and an open wrong-LinkedIn panel (synthetic data)](docs/img/review-page.png)

## How it works

```mermaid
flowchart LR
    T[Pre-game AI tiering] --> S[Seed answers<br/>verdicts table]
    S --> L["Postmark email<br/>6-digit code, 14-day<br/>sliding expiry"]
    L --> P["Flask list page<br/>test page of 10,<br/>then 100 per page<br/>~4:00 paced clock"]
    P -->|tap| V["Answer saved<br/>relationship type +<br/>one suggestion"]
    V -->|Wrong LinkedIn| C["Serper.dev search on<br/>last email<br/>RapidAPI<br/>Professional Network<br/>Data<br/>swap in place"]
    P -->|Next| A[Light save<br/>direct answers only]
    P -->|Submit| F["Background, under a<br/>lock:<br/>wrong match -> do<br/>not contact<br/>Claude Haiku<br/>sub-type<br/>global rank A -> B<br/>-> C"]
    A & F --> DB[("Contacts<br/>SQLite here,<br/>Supabase Postgres in<br/>production")]
    L -. preview .-> SB[(Sandbox copy<br/>never applied)]
```

1. **Seed.** Every contact gets a pre-filled answer from the AI's tiering. The table records
   `seeded_at` separately from `reviewed_at`, so a confirmed answer and an AI guess never blur.
2. **Link.** The operator sends a Postmark email with a 6-digit code. The code maps to the
   client, an expiry and a preview flag; every call pushes the 14-day expiry forward, and every
   route works only on the contacts of the client the code belongs to.
3. **Review.** Page 1 holds the 10 best digest candidates: past clients not suggested in the last
   183 days, ranked by job change, reactivation quality, billing or project history, then
   headshot. Later pages hold 100 each. The answers map to tiers: client A, prospect B,
   connector C, do not contact E. Important keeps the tier and ranks the contact first in it.
4. **Fix matches.** Wrong LinkedIn searches Google through Serper.dev on the last-contacted
   email, drops the current profile and anyone without the same first or last name, and enriches
   up to three candidates through RapidAPI. A swap carries the email and inbox history to the
   right person and asks the founder to judge them fresh.
5. **Apply.** Next writes the page's direct answers with no LLM and no ranking. Submit runs once
   in the background: unresolved wrong matches become do not contact, Claude Haiku labels each
   connector (peer, vendor, partner, freelancer and so on), and every A/B/C contact gets one
   gapless rank. Unreachable emails stay in Tier D with their would-be tier kept.

More detail: [docs/architecture.md](docs/architecture.md).

## Results in production

The game was used with client onboarding in June 2026, on rosters of 2,000 to 3,000 contacts per
client, at 100 contacts per page and about four minutes per page. Its job was to put a human
check between the AI's first tiering and the first digest. What it showed is the point of this
repo: pre-filled answers turn a review into a scan, a per-page pace keeps people going where a
total would make them stop, and saving lightly on every page keeps paging instant on a large
roster. No other production figures are published here.

## Run it in 2 minutes

```bash
pip install -e . && python examples/run_demo.py
```

This starts the page on `http://127.0.0.1:5050` and prints a client link and a preview link.
`python examples/run_demo.py --no-serve` prints the summary only. Sample output (synthetic data,
mock adapters, trimmed):

```
Synthetic roster for one agency-side production client: 450 contacts
Pre-game AI tiers: A=58  B=117  C=223  D=42  E=10
Pages: 1 untimed test page of 10, then 5 pages of up to 100 (~4:00 each)

Page 1, the test page (best digest candidates first):
   1. Kelsey Robinson        Head of Creative · Bates-Thomas        [client] job change, reactivation high, billed before, headshot
   2. Matthew Carter         Marketing Manager · Cunningham PLC     [client] job change, reactivation high, no photo
   3. Troy Bullock           VP Marketing · Johnson PLC             [client] job change, reactivation high, headshot
   ...

One row as the client sees it:
  Kelsey Robinson  |  Head of Creative · Bates-Thomas
  Prev: VP Marketing · Kelly-Nelson (Jan 2020 – May 2022)
  kelsey.robinson@kellynelson.example.com · May 2021 · 5 years ago
  Pre-highlighted: client   [Client] [Prospect] [Connector]   [Important] [Do not contact] [Wrong LinkedIn]
```

`python examples/simulate_session.py` plays a whole session through the API, headless:

```
page  shown clock  time spent
   1      untimed           -
   2         4:00        4:18
   3         3:55        3:25
   4         3:55        4:11
   5         3:47        3:10
   6         3:47        2:00

What the founder changed:
   26  re-typed connector -> prospect
   24  marked Important
   10  marked Do not contact
    7  re-typed prospect -> client
    2  wrong LinkedIn, swapped in place
    1  wrong LinkedIn, no replacement

Submit: running -> done  (connector sub-types by mock Claude Haiku: 226 calls, once, on Submit)

Tier   before  after
  A        58     62
  B       117    135
  C       223    194
  D        42     39
  E        10     20

Global rank: 1..391, gapless, A -> B -> C; D/E unranked.
Operator preview: submit acknowledged; main table unchanged: True; sandbox rows after reset: 0
```

Regenerate the fixtures with `python scripts/make_sample_data.py` and run the tests with
`pytest -q`.

## Design decisions

- **Pre-fill, then pace.** Every answer starts filled in and each page gets about four minutes
  from a shared budget. Pre-filled answers invite rubber-stamping, so AI guesses and confirmed
  answers are stored apart. ([decisions 1-2](docs/decisions.md#1-pre-fill-every-answer-the-client-only-fixes-what-is-wrong))
- **Light save per page, heavy work once.** Paging never waits for an LLM or a re-rank. Ranks
  are stale between Next and Submit, which is fine because nothing reads them until Submit.
  ([decision 3](docs/decisions.md#3-light-save-on-every-page-heavy-work-once-on-submit))
- **Answers in their own table, previews in a sandbox.** Apply is the only path into the contact
  table, and an operator preview can never change it. A sandbox copy can drift from the live
  roster until it is reset. ([decisions 4-6](docs/decisions.md#4-verdicts-live-in-their-own-table))

## What I'd do next

- Use the stored time per page to set the clock per client, instead of one four-minute target.
- Sort later pages by how unsure the AI was, so the rows most likely to be wrong come first.
- Count how often each pre-filled answer is changed, and feed that back into the tiering rules.

## Stack

Python 3.9+, Flask, vanilla JavaScript, SQLite here and Supabase Postgres in production.
Serper.dev and RapidAPI Professional Network Data for wrong-LinkedIn candidates and the swap
enrichment, Postmark for the link email, Claude Haiku for connector sub-types. Mock adapters are
the default for the demo and tests. pytest, ruff, Faker for synthetic data, Playwright for the
screenshot.
