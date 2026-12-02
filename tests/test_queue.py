from datetime import date

from conftest import contact, pos

from cleaning_game.queue import (
    last_contacted_label,
    order_queue,
    page1_picks,
    page_bounds,
    page_count,
    past_role_at_date,
)

TODAY = date(2026, 6, 10)


def _slug(pk):
    return pk.split("/in/")[1].split("_")[0]


def test_page1_hard_rule_clients_not_recently_suggested_and_no_dnc():
    cs = [contact("ok", relationship_type="client"),
          contact("recent", relationship_type="client", last_suggested_at="2026-03-01"),
          contact("old", relationship_type="client", last_suggested_at="2025-06-01"),
          contact("prospect", relationship_type="prospect"),
          contact("dnc", relationship_type="client", do_not_contact=True)]
    assert {_slug(p) for p in page1_picks(cs, TODAY)} == {"ok", "old"}


def test_page1_ranking_order():
    cs = [contact("plain", relationship_type="client", headshot_url="/x.svg"),
          contact("billed", relationship_type="client", has_billing_relationship=True),
          contact("high", relationship_type="client", reactivation_quality="high"),
          contact("mover", relationship_type="client", job_changed=True)]
    assert [_slug(p) for p in page1_picks(cs, TODAY)] == ["mover", "high", "billed", "plain"]


def test_page1_backfills_from_tier_a():
    cs = [contact("client", relationship_type="client"),
          contact("tier-a", relationship_type="prospect", tier="A"),
          contact("tier-b", relationship_type="prospect", tier="B")]
    assert [_slug(p) for p in page1_picks(cs, TODAY)] == ["client", "tier-a"]


def test_queue_puts_page1_first_then_headshots_first():
    cs = [contact("x", prior_score=99), contact("y", headshot_url="/y.svg", prior_score=1),
          contact("p1")]
    order = [_slug(c.pk) for c in order_queue(cs, [cs[2].pk])]
    assert order == ["p1", "y", "x"]


def test_paging_is_10_then_100():
    assert page_bounds(0, 450, 10) == (0, 10)
    assert page_bounds(1, 450, 10) == (10, 110)
    assert page_bounds(5, 450, 10) == (410, 450)
    assert page_count(450, 10) == 6 and page_count(10, 10) == 1 and page_count(0, 10) == 0


def test_prev_role_email_domain_beats_fuzzy_dates():
    roles = [pos("Globex", "Brand Lead", "2014-03", "2016-01"),
             pos("Initech", "Producer", "2012-01", "2014-02")]
    # Dated inside Globex, but the email was sent from Initech: the email wins.
    got = past_role_at_date(roles, "2014-03-07", "sam@initech.example.com", "2020-01")
    assert got.company == "Initech"


def test_prev_role_nothing_when_last_contact_was_in_current_role():
    roles = [pos("Globex", "Brand Lead", "2014-03", "2016-01")]
    assert past_role_at_date(roles, "2022-05-01", "sam@acme.example.com", "2018-01") is None


def test_prev_role_date_window_then_gap_fallback():
    roles = [pos("Globex", "Brand Lead", "2014-03", "2016-01"),
             pos("Initech", "Producer", "2010-01", "2013-06")]
    assert past_role_at_date(roles, "2015-02-01", "", "2018-01").company == "Globex"
    assert past_role_at_date(roles, "2013-11-01", "", "2018-01").company == "Initech"


def test_last_contacted_label():
    assert last_contacted_label("2024-03-15", TODAY) == "Mar 2024 · 2 years ago"
    assert last_contacted_label("2026-06-02", TODAY) == "Jun 2026 · this month"
    assert last_contacted_label("2026-01-02", TODAY) == "Jan 2026 · 5 months ago"
    assert last_contacted_label("", TODAY) == ""
