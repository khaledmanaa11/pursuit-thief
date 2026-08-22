"""The routing decision alone: which seat, which sub-game, and what is refused.

Pure arithmetic over a greeting dict -- no client, no server, no event loop. The
four schedule rows are the load-bearing cases: our natural seat flips with the
alphabetical order of the two group ids, and the sub-game's parity flips it
again, so a gateway that got either half backwards sends every message of a
six-sub-game series to the wrong process.
"""

from __future__ import annotations

import pytest

from pursuit.kit.gateway_routing import (
    NO_CURRENT,
    REFUSED_KEY,
    decision_line,
    refusal,
    route_for_greeting,
    sub_game_number,
    their_group_id,
)
from pursuit.kit.outcome import Role
from pursuit.kit.tools import OK_KEY, TOOL_RECEIVE_TURN
from tests.unit.kit.gateway_fixtures import AFTER_US, BEFORE_US, OURS, greeting


@pytest.mark.parametrize(
    ("their_group", "number", "expected"),
    [
        (AFTER_US, 1, Role.POLICE),   # we sort first -> natural police, odd sub-game
        (AFTER_US, 2, Role.THIEF),    # ... and the other seat on an even one
        (BEFORE_US, 1, Role.THIEF),   # they sort first -> our natural seat is thief
        (BEFORE_US, 4, Role.POLICE),
    ],
)
def test_the_schedule_follows_group_order_and_sub_game_parity(their_group, number, expected):
    assert route_for_greeting(OURS, greeting(their_group, number)) == (expected, number)


def test_route_for_greeting_refuses_an_opponent_claiming_our_own_group_id():
    with pytest.raises(ValueError, match="no alphabetical order to break"):
        route_for_greeting(OURS, greeting(OURS, 1))


def test_route_for_greeting_refuses_a_sub_game_number_below_the_first():
    with pytest.raises(ValueError, match="sub-game numbers start at the first"):
        route_for_greeting(OURS, greeting(AFTER_US, 0))


def test_sub_game_number_falls_back_to_the_kits_32_hex_digit_greeting_nonce():
    assert sub_game_number(greeting(AFTER_US, None, nonce=f"{3:032x}")) == 3


def test_sub_game_number_refuses_a_nonce_that_is_not_the_kits_form():
    with pytest.raises(KeyError, match="32-hex-digit form"):
        sub_game_number(greeting(AFTER_US, None, nonce="deadbeef"))


def test_sub_game_number_refuses_a_non_integer_declaration():
    with pytest.raises(TypeError, match="'sub_game_number' must be an int"):
        sub_game_number({"sub_game_number": "3"})


def test_their_group_id_reads_the_top_level_first_then_the_identity_block():
    assert their_group_id(greeting(AFTER_US)) == AFTER_US
    assert their_group_id({"identity": {"group_id": BEFORE_US}}) == BEFORE_US


def test_their_group_id_refuses_a_greeting_that_names_no_group():
    with pytest.raises(KeyError, match="no usable 'group_id'"):
        their_group_id({"identity": {}})
    with pytest.raises(TypeError, match="must be a JSON object"):
        their_group_id(["greeting"])


def test_refusal_is_a_fresh_negative_answer_every_time():
    first, second = refusal(NO_CURRENT), refusal(NO_CURRENT)
    assert first == {OK_KEY: False, REFUSED_KEY: NO_CURRENT} and first is not second


def test_decision_line_names_the_tool_the_seat_and_the_sub_game_only():
    line = decision_line(TOOL_RECEIVE_TURN, Role.THIEF, 4)
    assert line == "kit gateway: receive_turn -> our thief seat (sub-game 4)"
