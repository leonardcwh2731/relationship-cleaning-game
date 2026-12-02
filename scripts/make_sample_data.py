"""Generate the synthetic roster the demo and tests use. Fixed seed; nothing is real.

Writes data/sample/:
  client.json          one fictional agency client (an archetype, not a real account)
  contacts.json        450 contacts as the pre-game AI tiering left them
  search_results.json  fake Google results keyed by last-contacted email (wrong-LinkedIn rows)
  profiles.json        fake LinkedIn profiles for those results
"""

from __future__ import annotations

import json
import random
import re
from pathlib import Path

from faker import Faker

SEED = 2731
N_CONTACTS = 450
OUT = Path(__file__).resolve().parents[1] / "data" / "sample"
CLIENT_EMAIL = "founder@example.com"

fake = Faker("en_US")
Faker.seed(SEED)
rng = random.Random(SEED)

CONNECTOR_TITLES = [
    "Freelance Editor", "Independent Producer", "Account Executive", "Sales Director",
    "Head of Partnerships", "Events Manager", "Production Coordinator", "Executive Assistant",
    "Creative Director", "Director of Photography", "Art Director",
]
BUYER_TITLES = [
    "VP Marketing", "Head of Brand", "Brand Director", "CMO", "Marketing Manager",
    "Director of Content", "Head of Creative", "Senior Brand Manager", "Founder", "CEO",
]


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def ym(year: int, month: int) -> str:
    return f"{year:04d}-{month:02d}"


def company() -> str:
    return fake.company().replace(",", "")


def make_positions(current_start: str) -> list:
    """1-3 past roles, newest first, each ending on or before the next one starts."""
    roles, end = [], current_start
    for _ in range(rng.randint(1, 3)):
        end_year = int(end[:4])
        start_year = end_year - rng.randint(1, 4)
        roles.append({"company": company(),
                      "title": rng.choice(BUYER_TITLES + CONNECTOR_TITLES),
                      "start": ym(start_year, rng.randint(1, 12)),
                      "end": min(ym(end_year, rng.randint(1, 6)), end)})
        end = ym(start_year, 1)
    return roles


def make_contact(i: int) -> dict:
    first, last = fake.first_name(), fake.last_name()
    name = f"{first} {last}"
    rel = rng.choices(["client", "prospect", "connector"], weights=[15, 30, 55])[0]
    title = rng.choice(CONNECTOR_TITLES if rel == "connector" else BUYER_TITLES)
    co = company()
    last_year = rng.randint(2014, 2026)
    last_date = f"{last_year}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"[:10]
    if last_date > "2026-06-01":
        last_date = "2026-05-20"
    job_changed = rng.random() < 0.12
    if job_changed:  # moved to the current role after the last conversation
        ly, lm = int(last_date[:4]), int(last_date[5:7])
        cy, cm = ly + rng.randint(0, 2), lm + 1
        if cm > 12:
            cy, cm = cy + 1, 1
        current_start = min(ym(cy, cm), "2026-06")
    else:
        current_start = ym(rng.randint(2010, int(last_date[:4])), rng.randint(1, 12))
        if current_start > last_date[:7]:
            current_start = ym(int(last_date[:4]), 1)
    positions = make_positions(current_start)
    # The address they last wrote from: a job changer wrote from their previous employer.
    mail_co = positions[0]["company"] if job_changed else co
    work_email = f"{first.lower()}.{last.lower()}@{slug(mail_co)[:18]}.example.com"
    r = rng.random()
    last_suggested = ("2026-03-02" if r < 0.10 else "2025-05-14" if r < 0.20 else "")
    email_status = "verified" if rng.random() < 0.88 else "not_found"
    dnc = rng.random() < 0.03
    tier = "E" if dnc else ("D" if email_status != "verified" else
                            {"client": "A", "prospect": "B", "connector": "C"}[rel])
    narrative = rng.choice([
        "Worked together on two campaign launches.", "Met at an industry panel; light follow-up.",
        "Former colleague from an earlier studio.", "Asked for a quote once; no project followed.",
        "Long email thread about a brand film; delivered and invoiced.",
    ])
    return {
        "pk": f"https://www.linkedin.com/in/{slug(first)}-{slug(last)}-{i:04d}_{CLIENT_EMAIL}",
        "client_email": CLIENT_EMAIL,
        "full_name": name,
        "job_title": title,
        "company": co,
        "linkedin_url": f"https://www.linkedin.com/in/{slug(first)}-{slug(last)}-{i:04d}",
        "work_email": work_email,
        "email_status": email_status,
        "headshot_url": f"/avatar/{slug(first)}-{slug(last)}.svg" if rng.random() < 0.7 else "",
        "last_interaction_date": last_date,
        "last_suggested_at": last_suggested,
        "current_start": current_start,
        "past_positions": positions,
        "relationship_type": rel,
        "reactivation_quality": rng.choices(["high", "medium", "low"], weights=[2, 3, 5])[0],
        "job_changed": job_changed,
        "has_billing_relationship": rel == "client" and rng.random() < 0.5,
        "project_count": rng.randint(0, 4) if rel != "connector" else 0,
        "narrative": narrative,
        "prior_score": round(rng.uniform(0, 100), 1),
        "tier": tier,
        "intended_tier": {"client": "A", "prospect": "B", "connector": "C"}[rel]
        if tier == "D" else "",
        "do_not_contact": dnc,
    }


def wrong_linkedin_fixtures(contacts: list) -> tuple:
    """For a handful of contacts, fake search results: their own profile, a colleague with a
    different name, and two same-name people (the likely right one first)."""
    results, profiles = {}, {}
    for c in rng.sample(contacts, 40):
        first, last = c["full_name"].split(" ", 1)
        own = c["linkedin_url"]
        alt1 = f"https://www.linkedin.com/in/{slug(first)}{slug(last)}-alt"
        alt2 = f"https://www.linkedin.com/in/{slug(first)}-{slug(last)}-2"
        colleague_name = fake.name()
        colleague = f"https://www.linkedin.com/in/{slug(colleague_name)}-colleague"
        results[c["work_email"].lower()] = [own + "/", colleague, alt1, alt2]
        co = c["work_email"].split("@")[1].split(".")[0].title()
        for url, nm, comp in ((alt1, c["full_name"], co), (alt2, c["full_name"], company()),
                              (colleague, colleague_name, co)):
            title = rng.choice(BUYER_TITLES)
            profiles[url] = {
                "full_name": nm, "headline": f"{title} at {comp}", "company": comp,
                "headshot_url": "/avatar/" + "-".join(slug(w) for w in nm.split()) + ".svg",
                "positions": [{"company": comp, "title": title, "start": "2023-02", "end": ""},
                              {"company": company(), "title": rng.choice(BUYER_TITLES),
                               "start": "2019-04", "end": "2023-01"}],
            }
    return results, profiles


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    contacts = [make_contact(i) for i in range(1, N_CONTACTS + 1)]
    results, profiles = wrong_linkedin_fixtures(contacts)
    client = {"client_email": CLIENT_EMAIL, "client_name": "Jordan",
              "archetype": "agency-side production client"}
    for name, data in (("client.json", client), ("contacts.json", contacts),
                       ("search_results.json", results), ("profiles.json", profiles)):
        (OUT / name).write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")
    print(f"wrote {len(contacts)} contacts, {len(results)} wrong-LinkedIn search fixtures "
          f"to {OUT}")


if __name__ == "__main__":
    main()
