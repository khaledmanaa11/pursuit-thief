"""The wire<->internal arithmetic, asserted rather than trusted.

`bridge_physics`'s docstring claims our `(row, col)` convention and the kit's
are IDENTICAL, so nothing is re-ordered at the bridge. The first test proves
that against `constants.Direction` instead of leaving it as a paragraph a
reader has to believe.
"""

from __future__ import annotations

import pytest

from pursuit.constants import Direction
from pursuit.kit.bridge_physics import (
    MOVE_DELTAS,
    MOVE_ORDER,
    STAY,
    destination,
    engine_role,
    hottest,
    manhattan,
    nearest_legal_token,
    smell_likelihood,
    token_for,
)

BOARD = 7
WEIGHT = 4.0
ALL_TOKENS = ("MOVE:N", "MOVE:S", "MOVE:E", "MOVE:W", STAY)


def test_the_kits_tokens_are_our_own_directions_unreordered() -> None:
    """`MOVE:N` is row-1 on both sides: origin top-left, index base 0."""
    assert MOVE_DELTAS["MOVE:N"] == Direction.NORTH.value == (-1, 0)
    assert MOVE_DELTAS["MOVE:S"] == Direction.SOUTH.value == (1, 0)
    assert MOVE_DELTAS["MOVE:E"] == Direction.EAST.value == (0, 1)
    assert MOVE_DELTAS["MOVE:W"] == Direction.WEST.value == (0, -1)
    assert MOVE_DELTAS[STAY] == Direction.STAY.value == (0, 0)
    assert set(MOVE_ORDER) == set(MOVE_DELTAS) and MOVE_ORDER[-1] == STAY


@pytest.mark.parametrize(("role", "seat"), [("police", "cop"), ("cop", "cop"), ("thief", "thief")])
def test_engine_role_accepts_both_spellings(role: str, seat: str) -> None:
    assert engine_role(role) == seat


@pytest.mark.parametrize("role", ["POLICE", "robber", "", None])
def test_engine_role_refuses_anything_else(role: object) -> None:
    with pytest.raises(ValueError, match="engine_role"):
        engine_role(role)


def test_manhattan_is_the_l1_distance() -> None:
    assert manhattan((0, 0), (0, 0)) == 0
    assert manhattan((1, 2), (4, 6)) == 7


def test_destination_applies_the_token() -> None:
    assert destination((3, 3), "MOVE:N") == (2, 3)
    assert destination((3, 3), STAY) == (3, 3)


def test_destination_names_an_unknown_token() -> None:
    with pytest.raises(KeyError, match="MOVE:NE"):
        destination((3, 3), "MOVE:NE")


def test_token_for_finds_the_single_step() -> None:
    assert token_for((3, 3), (3, 4)) == "MOVE:E"
    assert token_for((3, 3), (3, 3)) == STAY


@pytest.mark.parametrize("dest", [(2, 2), (5, 3), (3, 3 + 2)])
def test_token_for_refuses_to_coerce_a_diagonal_or_a_jump(dest: tuple) -> None:
    """None, not "the nearest thing that fits" -- coercion here would hide a
    brain returning a destination the kit's physics never offered."""
    assert token_for((3, 3), dest) is None


def test_nearest_legal_token_lands_closest_to_the_intended_cell() -> None:
    assert nearest_legal_token((3, 3), (0, 3), ALL_TOKENS) == "MOVE:N"
    assert nearest_legal_token((3, 3), (3, 6), ("MOVE:N", "MOVE:E", STAY)) == "MOVE:E"


def test_nearest_legal_token_prefers_a_step_over_standing_still_on_a_tie() -> None:
    """A tie between a real step and STAY resolves to the step (MOVE_ORDER)."""
    assert nearest_legal_token((3, 3), (2, 4), ("MOVE:N", STAY)) == "MOVE:N"


def test_nearest_legal_token_returns_stay_when_stay_is_all_there_is() -> None:
    assert nearest_legal_token((3, 3), (0, 0), (STAY,)) == STAY


def test_nearest_legal_token_refuses_an_empty_offer() -> None:
    """The kit always offers at least STAY, so empty means a lost observation."""
    with pytest.raises(ValueError, match="nearest_legal_token"):
        nearest_legal_token((3, 3), (0, 0), ())


def test_nearest_legal_token_names_a_token_outside_the_kits_five() -> None:
    with pytest.raises(KeyError, match="MOVE:NE"):
        nearest_legal_token((3, 3), (0, 0), ("MOVE:NE",))


def test_hottest_returns_the_strongest_cell() -> None:
    assert hottest({(0, 0): 0.3, (5, 2): 0.9, (1, 1): 0.6}) == (5, 2)


def test_hottest_breaks_ties_lexicographically() -> None:
    """Matches the kit's own `rules/scent.hottest`, so a seeded replay of a
    shared grid picks the same cell on both sides of the wire."""
    assert hottest({(4, 1): 0.6, (2, 5): 0.6, (2, 3): 0.6}) == (2, 3)


def test_hottest_of_an_empty_grid_is_none() -> None:
    assert hottest({}) is None


def test_smell_likelihood_is_neutral_plus_the_weighted_share() -> None:
    grid = smell_likelihood({(1, 1): 0.6, (2, 2): 0.2}, BOARD, WEIGHT)
    assert grid[1][1] == pytest.approx(1.0 + WEIGHT * 0.75)
    assert grid[2][2] == pytest.approx(1.0 + WEIGHT * 0.25)
    assert grid[0][0] == 1.0


def test_smell_likelihood_never_zeroes_a_cell() -> None:
    """BeliefMap invariant 2: a reading that explains nothing must not zero it."""
    grid = smell_likelihood({(6, 6): 0.9}, BOARD, WEIGHT)
    assert min(value for row in grid for value in row) >= 1.0


def test_an_empty_or_all_zero_grid_is_an_exact_no_op() -> None:
    for smell in ({}, {(0, 0): 0.0, (1, 1): 0.0}):
        grid = smell_likelihood(smell, BOARD, WEIGHT)
        assert grid == [[1.0] * BOARD for _ in range(BOARD)]


@pytest.mark.parametrize(
    ("smell", "weight", "match"),
    [
        ({(0, 0): 0.5}, 0.0, "weight"),
        ({(0, 0): 0.5}, -1.0, "weight"),
        ({(0, 0): -0.5}, WEIGHT, "negative intensity"),
        ({(7, 0): 0.5}, WEIGHT, "outside"),
        ({(-1, 0): 0.5}, WEIGHT, "outside"),
    ],
)
def test_smell_likelihood_names_the_offending_value(smell, weight, match) -> None:
    with pytest.raises(ValueError, match=match):
        smell_likelihood(smell, BOARD, weight)
