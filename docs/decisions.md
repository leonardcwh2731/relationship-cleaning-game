# Design decisions

## 1. Pre-fill every answer; the client only fixes what is wrong

The pre-game tiering already gets most contacts right. Showing an empty form asks the founder to
re-do that work. Showing the AI's answer pre-highlighted turns each row into a glance: most rows
need no tap at all.

Trade-off: a pre-filled answer invites rubber-stamping. The verdicts table keeps `seeded_at`
(the AI said so) apart from `reviewed_at` (the client touched it), so it is always clear which
answers a person actually confirmed.

## 2. A paced clock instead of a progress bar

A roster of 2,000 to 3,000 contacts is 20 to 30 pages of 100. A progress bar shows how far there
is to go, which is what makes people stop. A per-page clock of about four minutes sets a pace and
says nothing about the total. The budget is shared: an overrun shortens later pages a little, and
finishing early does not bank time. The test page is untimed so the first impression is calm.

Trade-off: a clock can feel like pressure. It never forces anything: at 0:00 it keeps counting
into negative numbers, and there is a pause button. Time per page is stored so the target can be
tuned from real use.

## 3. Light save on every page, heavy work once on Submit

Next saves only the client's direct answers: relationship type, tier, do not contact, important.
No LLM call and no ranking, so paging stays instant and the main table keeps up with the client
page by page. Submit runs the expensive steps once, in the background, under a per-client lock:
sub-types, wrong-LinkedIn resolution and the global rank. The rank is continuous across A, B and
C, so it can only be computed when every page is in.

Trade-off: between Next and Submit the contact table has new tiers but stale ranks. That is
acceptable because nothing downstream reads rank until the review is submitted.

## 4. Verdicts live in their own table

Answers go to `verdicts`, never straight into `contacts`. Apply is the only path from one to the
other. This keeps an audit of what the client said, lets an edit re-open an already-applied row
(`applied_at` is cleared), and makes the preview sandbox simple: preview answers are just rows
with `is_preview = 1`.

Trade-off: two sources of truth for a short window. The apply step is idempotent, so running it
again is always safe.

## 5. Wrong LinkedIn resolves late, and a swap is a new person

Flagging a profile as wrong does not delete anything during the session. The client may find the
right profile three pages later, or change their mind. A swap replaces the row in place with a
freshly enriched card and no carried verdict, because it is a different person and the client
should judge them fresh. The work email and inbox history move with it, since those conversations
belong to the right person. Only on Submit does a flag with no replacement become do not contact.

Trade-off: a contact flagged and never fixed stays reachable until Submit. Submit is the only
moment the roster is used for ranking, so nothing acts on it in between.

## 6. Operator preview in a sandbox

The operator plays the exact client experience before sending it. A preview link snapshots the
client's contacts into a sandbox table, and every preview read, write and swap goes there. A
preview Submit is acknowledged and never applied. Reset wipes the sandbox, preview answers and
preview codes.

Trade-off: a snapshot can drift from the live roster while the preview is open. Resetting and
re-issuing the preview link refreshes it.
