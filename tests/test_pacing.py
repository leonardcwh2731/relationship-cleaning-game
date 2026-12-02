from cleaning_game.pacing import PageBudget, format_clock


def test_budget_covers_timed_pages_only_and_page0_is_untimed():
    b = PageBudget(total_pages=6)
    assert b.budget == 5 * 240
    assert b.allotment(0) == 0
    assert b.leave(0, 999) == 5 * 240   # the test page never spends budget


def test_overrun_shrinks_later_pages():
    b = PageBudget(total_pages=6)
    b.leave(1, 258)
    assert round(b.allotment(2)) == 236 and b.allotment(2) < 240


def test_underrun_does_not_roll_forward():
    b = PageBudget(total_pages=6)
    b.leave(1, 60)
    assert b.allotment(2) == 240           # capped at 4:00, no bonus time


def test_clock_goes_negative_and_keeps_counting():
    assert format_clock(239.4) == "3:59"
    assert format_clock(-18) == "-0:18"
