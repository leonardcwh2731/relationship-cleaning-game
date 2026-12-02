from datetime import timedelta

from conftest import CLIENT, OTHER, Clock

from cleaning_game.access import issue_code, resolve_code
from cleaning_game.store import Store


def test_code_is_numeric_and_resolves_to_client_and_preview_flag():
    s, clock = Store(), Clock()
    code = issue_code(s, CLIENT, is_preview=True, clock=clock)
    assert code.isdigit() and len(code) == 6
    assert resolve_code(s, code, clock=clock) == (CLIENT, True)
    assert resolve_code(s, "000000x", clock=clock) == (None, False)


def test_expiry_slides_forward_on_use():
    s, clock = Store(), Clock()
    code = issue_code(s, CLIENT, clock=clock)
    for _ in range(4):                       # used every 10 days: 40 days total, still alive
        clock.now += timedelta(days=10)
        assert resolve_code(s, code, clock=clock)[0] == CLIENT


def test_expires_after_14_idle_days():
    s, clock = Store(), Clock()
    code = issue_code(s, CLIENT, clock=clock)
    clock.now += timedelta(days=14, minutes=1)
    assert resolve_code(s, code, clock=clock) == (None, False)


def test_active_code_of_another_client_is_never_reused():
    s, clock = Store(), Clock()
    issue_code(s, OTHER, clock=clock, generate=lambda: "111111")
    seq = iter(["111111", "222222"])
    code = issue_code(s, CLIENT, clock=clock, generate=lambda: next(seq))
    assert code == "222222"
    assert resolve_code(s, "111111", clock=clock)[0] == OTHER
