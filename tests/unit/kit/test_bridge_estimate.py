"""Regime B's two readings of the rival smell grid, as pure functions of a belief map.

`estimate` is the placeholder the bridge puts in the opponent's `GameState` seat when the
wire gave no exact cell; `fold_smell` is the likelihood fold that precedes `decide()`. Both
must be exact no-ops in the shapes that mean "nothing to read" -- a raw brain with no map,
an empty grid -- and must never zero a cell, because `BeliefMap` invariant 2 forbids it.
"""

from __future__ import annotations

import pytest

from pursuit.kit.bridge_estimate import estimate, fold_smell
from pursuit.strategy.belief import BeliefMap

BOARD_SIZE = 7
WEIGHT = 4.0
OWN = (3, 3)
HOT = (5, 2)
SMELL = {HOT: 0.9, (5, 3): 0.6}


def test_estimate_prefers_the_belief_argmax() -> None:
    belief = BeliefMap(BOARD_SIZE, "thief")
    belief.observe_exact((1, 4))
    assert estimate(belief, SMELL, OWN) == (1, 4)


def test_estimate_without_a_map_is_the_hottest_smelled_cell() -> None:
    assert estimate(None, SMELL, OWN) == HOT


def test_estimate_with_nothing_to_read_is_our_own_cell() -> None:
    """The one cell we are certain is on the board and not a barrier."""
    assert estimate(None, {}, OWN) == OWN


def test_fold_smell_moves_the_argmax_to_the_hottest_cell() -> None:
    belief = BeliefMap(BOARD_SIZE, "thief")
    assert belief.argmax() == (0, 0)  # a fresh uniform prior
    fold_smell(belief, SMELL, BOARD_SIZE, WEIGHT)
    assert belief.argmax() == HOT


def test_fold_smell_never_zeroes_a_cell() -> None:
    belief = BeliefMap(BOARD_SIZE, "thief")
    fold_smell(belief, SMELL, BOARD_SIZE, WEIGHT)
    assert min(p for row in belief.posterior() for p in row) > 0.0


def test_fold_smell_uses_the_configured_weight() -> None:
    """`L(c) = 1 + weight * share(c)` with the whole share on one cell."""
    belief = BeliefMap(BOARD_SIZE, "thief")
    fold_smell(belief, {HOT: 0.5}, BOARD_SIZE, WEIGHT)
    others = BOARD_SIZE * BOARD_SIZE - 1
    expected = (1.0 + WEIGHT) / (1.0 + WEIGHT + others)
    assert belief.posterior()[HOT[0]][HOT[1]] == pytest.approx(expected)


def test_fold_smell_with_an_empty_grid_is_an_exact_no_op() -> None:
    belief = BeliefMap(BOARD_SIZE, "thief")
    before = belief.posterior()
    fold_smell(belief, {}, BOARD_SIZE, WEIGHT)
    assert belief.posterior() == before


def test_fold_smell_without_a_map_is_a_no_op() -> None:
    fold_smell(None, SMELL, BOARD_SIZE, WEIGHT)  # a raw brain has no map to fold into


def test_fold_smell_refuses_a_non_positive_weight() -> None:
    """`belief.json` owns the weighting, and a non-positive one is a misconfiguration."""
    with pytest.raises(ValueError, match="weight"):
        fold_smell(BeliefMap(BOARD_SIZE, "thief"), SMELL, BOARD_SIZE, 0.0)


def test_fold_smell_refuses_a_cell_off_the_board() -> None:
    with pytest.raises(ValueError, match="outside"):
        fold_smell(BeliefMap(BOARD_SIZE, "thief"), {(7, 0): 0.9}, BOARD_SIZE, WEIGHT)
