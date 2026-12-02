from conftest import contact

from cleaning_game.tiers import assign_global_rank, tier_for, with_reachability


def test_relationship_types_map_to_tiers():
    assert [tier_for(r, "") for r in ("client", "prospect", "connector")] == ["A", "B", "C"]
    assert tier_for("", "") is None


def test_do_not_contact_wins_and_important_never_changes_tier():
    assert tier_for("client", "do_not_contact") == "E"
    assert tier_for("prospect", "important") == "B"
    assert tier_for("connector", "wrong_linkedin") == "C"


def test_unreachable_overlays_d_and_keeps_intended_tier():
    assert with_reachability("A", "not_found") == ("D", "A")
    assert with_reachability("B", "verified") == ("B", "")
    assert with_reachability("E", "not_found") == ("E", "")  # do-not-contact beats D


def test_global_rank_is_gapless_a_then_b_then_c_with_important_on_top():
    cs = [contact("c1", tier="C", prior_score=99), contact("b1", tier="B", prior_score=10),
          contact("a1", tier="A", prior_score=10), contact("a2", tier="A", prior_score=90),
          contact("a3", tier="A", prior_score=5, important=True),
          contact("d1", tier="D"), contact("e1", tier="E")]
    ranked = assign_global_rank(cs)
    assert [c.pk.split("/in/")[1].split("_")[0] for c in ranked] == ["a3", "a2", "a1", "b1", "c1"]
    assert [c.rank for c in ranked] == [1, 2, 3, 4, 5]
    assert {c.rank for c in cs if c.tier in "DE"} == {None}
