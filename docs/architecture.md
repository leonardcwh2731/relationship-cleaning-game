# Architecture

## Flow

```mermaid
%%{init: {"htmlLabels": false, "flowchart": {"htmlLabels": false}}}%%
flowchart TD
    T["AI pre-fills<br/>each answer"] --> L["Email a code<br/>(Postmark)"]
    L -->|"preview"| SB[("Practice<br/>copy")]
    L -->|"client"| Q
    SB --> Q["Load only<br/>this client"]
    Q --> P["Top 10, then<br/>100 a page,<br/>4-min clock"]
    P --> V["Save type<br/>and one<br/>choice"]
    V --> W{"Wrong<br/>LinkedIn?"}
    W -->|"yes"| C["Find up to 3<br/>(Serper +<br/>RapidAPI)"]
    C --> SW["Swap in the<br/>right person"]
    P -->|"Next"| A["Quick save,<br/>answers only"]
    P -->|"Submit"| F["Finish in<br/>background"]
    F --> F1["No fix:<br/>do not<br/>contact"]
    F --> F2["Label each<br/>connector<br/>(Claude)"]
    F --> F3["Rank all,<br/>A then B<br/>then C"]
    F1 & F2 & F3 --> DB[("Save the<br/>contacts")]
    A --> DB
```

## Tables (SQLite here, Supabase Postgres in production)

| Table | Holds | Written by |
|---|---|---|
| `contacts` | the roster as the pipeline sees it | apply-page (light), finalize (heavy), swap |
| `sandbox_contacts` | a per-client copy for operator previews | preview link, preview swap |
| `verdicts` | one answer per (client, contact, is_preview) | seed, every tap |
| `access_codes` | code -> client, expiry, is_preview | send-link; expiry slides on use |
| `page_timing` | seconds per page, pauses excluded | the page, on leaving it |
| `swaps` | audit of wrong-LinkedIn replacements | swap |
| `submissions` | Submit status per client | submit / finalize |

## Rules in one place

- **Tier mapping** (`tiers.py`): client A, prospect B, connector C, do not contact E (wins).
  Important does not change the tier; it ranks the contact first inside its tier. An unreachable
  email overlays Tier D and keeps the would-be tier in `intended_tier`.
- **Page 1** (`queue.page1_picks`): relationship type client and not suggested in the last 183
  days. Ranked by job change, reactivation quality high to low, billing or project evidence,
  then headshot. Backfilled from Tier A. This is the first version of the production rule;
  production later required a headshot and two years since the last contact, and put any
  operator-pinned contacts first.
- **Prev line** (`queue.past_role_at_date`): the past role whose company matches the
  last-contacted email's domain; otherwise nothing if the last contact was in the current role;
  otherwise the role whose dates contain the last contact; otherwise the most recent role that
  ended before it.
- **Pacing** (`pacing.py`, mirrored in `static/game.js`): budget = timed pages x 4:00; each page
  shows `min(4:00, budget / pages left)`; leaving subtracts `max(spent, shown)`.

## Tools

| Tool | Adapter | Used for | Billing model |
|---|---|---|---|
| Flask | `app.py` | the page and JSON API | - |
| Serper.dev | `adapters/serper.py` | Google search on the last-contacted email | per search |
| RapidAPI Professional Network Data | `adapters/rapidapi_linkedin.py` | candidate profiles and the swap enrichment | per call |
| Postmark | `adapters/postmark.py` | the link email | per email |
| Claude Haiku | `adapters/anthropic_haiku.py` | connector sub-type on Submit | per token |
| Supabase Postgres | `store.py` (SQLite stand-in) | storage | - |

Mocks in `adapters/mock.py` are the default. `CLEANING_GAME_LIVE=1` switches `bootstrap.py` to
the real adapters. Tests never use the network: the real adapters are tested with a fake
transport.
