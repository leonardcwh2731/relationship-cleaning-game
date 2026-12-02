# Architecture

## Flow

```mermaid
flowchart TD
    T["Pre-game AI tiering<br/>client / prospect /<br/>connector"] --> S["Seed verdicts table<br/>seeded_at, no<br/>reviewed_at"]
    S --> L["Operator: send link<br/>Postmark email,<br/>6-digit code"]
    L -->|preview| SB[(Sandbox snapshot<br/>sandbox_contacts)]
    L -->|client| Q
    SB --> Q["GET /api/queue<br/>client resolved from<br/>code<br/>14-day sliding<br/>expiry"]
    Q --> P1["Page 1: 10 best<br/>digest candidates<br/>untimed"]
    P1 --> PN["Pages of 100,<br/>headshots first<br/>~4:00 clock from a<br/>shared budget"]
    PN --> V["POST /api/verdict<br/>relationship type +<br/>one suggestion"]
    V --> W{Wrong LinkedIn?}
    W -->|yes| C["Serper.dev search on<br/>last email<br/>RapidAPI<br/>Professional Network<br/>Data<br/>up to 3 same-name<br/>candidates"]
    C --> SW["POST /api/swap<br/>fresh card in place,<br/>no carried verdict"]
    PN -->|Next| A["POST /api/apply-page<br/>LIGHT: direct<br/>answers only"]
    PN -->|Submit| F["Background finalize<br/>under a per-client<br/>lock"]
    F --> F1["Wrong LinkedIn, no<br/>replacement -> do<br/>not contact, Tier E"]
    F --> F2[Connector sub-type<br/>Claude Haiku, once]
    F --> F3["Global gapless rank<br/>A -> B -> C<br/>Important first in<br/>each tier"]
    F1 & F2 & F3 --> DB[(contacts)]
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
  then headshot. Backfilled from Tier A.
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
