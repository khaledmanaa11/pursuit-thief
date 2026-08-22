"""The endings, as pure functions -- who may see them and who may not.

The asymmetry under test is the book's whole hidden-position model: rules 46 and 47 end a
sub-game at a position only the THIEF can observe, and survival is a fact only the thief can
count. A police seat that could answer any of these would be reading the board it is forbidden
to hold, so every one of them refuses the police seat by construction rather than by a caller
remembering to ask politely.
"""

from __future__ import annotations

import pytest

from pursuit.kit.board import Board
from pursuit.kit.engine_terminal import capture_answer, self_captured, state_string, survived
from pursuit.kit.outcome import Outcome, Role

SIZE = 7
THRESHOLD = 35
BOARD = Board(SIZE)


def test_the_thief_answers_a_claim_that_found_it_with_caught_true() -> None:
    assert capture_answer(Role.THIEF, (3, 3), [3, 3]) == {"claim": [3, 3], "caught": True}


def test_the_thief_answers_a_claim_that_missed_and_still_echoes_the_cell() -> None:
    assert capture_answer(Role.THIEF, (3, 3), [0, 0]) == {"claim": [0, 0], "caught": False}


def test_nobody_answers_when_no_claim_arrived_and_the_police_never_answers() -> None:
    assert capture_answer(Role.THIEF, (3, 3), None) is None
    assert capture_answer(Role.POLICE, (3, 3), [3, 3]) is None


def test_capture_answer_refuses_a_claim_that_is_not_a_cell() -> None:
    with pytest.raises(ValueError, match=r"\[row, col\]"):
        capture_answer(Role.THIEF, (3, 3), [3, 3, 3])
    with pytest.raises(ValueError, match="referee"):
        capture_answer("referee", (3, 3), [3, 3])


def test_rule_46_a_barrier_on_our_own_cell_is_a_capture() -> None:
    assert self_captured(BOARD, Role.THIEF, (3, 3), {(3, 3)}) is Outcome.CAPTURE


def test_rule_47_a_thief_with_no_legal_move_is_captured() -> None:
    walls = {(2, 3), (4, 3), (3, 2), (3, 4)}
    assert self_captured(BOARD, Role.THIEF, (3, 3), walls) is Outcome.CAPTURE


def test_a_corner_thief_is_captured_by_two_barriers() -> None:
    assert self_captured(BOARD, Role.THIEF, (0, 0), {(1, 0), (0, 1)}) is Outcome.CAPTURE


def test_one_open_neighbour_is_not_a_capture_and_the_police_never_self_captures() -> None:
    assert self_captured(BOARD, Role.THIEF, (3, 3), {(2, 3), (4, 3), (3, 2)}) is None
    assert self_captured(BOARD, Role.POLICE, (3, 3), {(3, 3)}) is None


def test_self_captured_refuses_a_role_that_is_not_a_seat() -> None:
    with pytest.raises(ValueError, match="referee"):
        self_captured(BOARD, "referee", (3, 3), set())


def test_survival_is_at_or_past_the_threshold_and_is_the_thiefs_alone() -> None:
    assert survived(Role.THIEF, THRESHOLD - 1, THRESHOLD) is False
    assert survived(Role.THIEF, THRESHOLD, THRESHOLD) is True
    assert survived(Role.POLICE, THRESHOLD, THRESHOLD) is False


def test_survived_refuses_a_role_that_is_not_a_seat() -> None:
    with pytest.raises(ValueError, match="referee"):
        survived("referee", THRESHOLD, THRESHOLD)


def test_the_state_string_carries_our_own_cell_with_pythons_spacing() -> None:
    """SPEC §3 pins the space after the comma -- a compact separator is a different string."""
    got = state_string(BOARD, (2, 4), {(1, 1)})
    assert got == "grid=7x7;self=[2, 4];barriers=[[1, 1]]"


def test_the_state_string_sorts_its_barriers_and_never_names_the_rival() -> None:
    got = state_string(BOARD, (0, 0), {(4, 4), (1, 1)})
    assert got == "grid=7x7;self=[0, 0];barriers=[[1, 1], [4, 4]]"
    assert state_string(BOARD, (0, 0), set()) == "grid=7x7;self=[0, 0];barriers=[]"


def test_the_state_string_refuses_a_position_that_is_not_a_cell() -> None:
    with pytest.raises((IndexError, TypeError)):
        state_string(BOARD, (0,), set())
