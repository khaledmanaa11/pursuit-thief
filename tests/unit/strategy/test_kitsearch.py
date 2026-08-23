"""strategy/kitsearch.py: alpha-beta over the kit's rules, deepening against a deadline.

What this file proves. The search only ever answers with a successor it was offered; it
finds a forced capture for the cop and refuses an immediate loss for the thief within two
plies; it returns SOMETHING even when the clock has already run out, and never a half-
searched ply; it stops deepening once the horizon holds a forced ending; and two searchers
seeded alike choose alike, so a logged game replays. The refusals -- a terminal root, a
depth below one -- are ValueErrors rather than a silent STAY.
"""

from __future__ import annotations

import itertools
import random

import pytest

from pursuit.strategy.kitgame import COP, THIEF, successors
from pursuit.strategy.kitsearch import INFINITY, Searcher, SearchResult
from pursuit.strategy.kitvalue import TERMINAL
from tests.unit.strategy.kit_positions import RULES, position

GENEROUS = 5.0  # seconds -- the plies below finish in milliseconds
SHALLOW = 4


def _searcher(seed: int = 0, clock=None) -> Searcher:
    extra = {"clock": clock} if clock is not None else {}
    return Searcher(RULES, rng=random.Random(seed), **extra)


def test_the_choice_is_always_one_of_the_offered_successors() -> None:
    root = position()
    result = _searcher().search(root, budget_seconds=GENEROUS, max_depth=SHALLOW)
    assert isinstance(result, SearchResult)
    assert result.choice in successors(root, RULES)
    assert result.depth >= 1 and result.nodes > 0


def test_the_cop_finds_a_one_ply_capture() -> None:
    """Thief one step east of the cop: stepping on it (co-location) and walling it
    (rule 46) both end the game, and nothing the evaluation says about any other child
    can outweigh a terminal -- so the choice is one of those two."""
    root = position(thief=(0, 1), cop=(0, 0), to_move=COP)
    result = _searcher().search(root, budget_seconds=GENEROUS, max_depth=SHALLOW)
    assert result.choice.captured
    assert result.choice.cop == (0, 1) or (0, 1) in result.choice.barriers
    assert result.value == -TERMINAL + root.step


def test_a_forced_ending_stops_the_deepening_early() -> None:
    root = position(thief=(0, 1), cop=(0, 0), to_move=COP)
    result = _searcher().search(root, budget_seconds=GENEROUS, max_depth=SHALLOW)
    assert result.depth == 1


def test_the_thief_refuses_to_step_into_the_cops_reach() -> None:
    """From (1, 1) with the cop at (0, 1): stepping north lands ON the cop (its STAY then
    claims the cell) and staying leaves it adjacent (the cop steps on). Both lose at ply 2."""
    root = position(thief=(1, 1), cop=(0, 1), to_move=THIEF)
    result = _searcher().search(root, budget_seconds=GENEROUS, max_depth=2)
    assert result.choice.thief not in {(0, 1), (1, 1)}
    assert result.value > -TERMINAL + RULES.max_steps


def test_an_expired_clock_still_yields_a_legal_answer_and_never_raises() -> None:
    """The clock jumps a thousand seconds per read, so the deadline passes on the first
    check; the last COMPLETED ply (or the depth-0 fallback) is what comes back."""
    root = position()
    ticking = itertools.count(0, 1000.0)
    result = _searcher(clock=lambda: float(next(ticking))).search(
        root, budget_seconds=1.0, max_depth=14)
    assert result.choice in successors(root, RULES)
    assert 0 <= result.depth < 14


def test_a_zero_budget_on_the_real_clock_cuts_the_search_short() -> None:
    root = position()
    result = _searcher().search(root, budget_seconds=0.0, max_depth=14)
    assert result.choice in successors(root, RULES)
    assert result.depth < 14


def test_two_searchers_seeded_alike_choose_alike() -> None:
    root = position()
    first = _searcher(seed=5).search(root, budget_seconds=GENEROUS, max_depth=1)
    second = _searcher(seed=5).search(root, budget_seconds=GENEROUS, max_depth=1)
    assert first.choice == second.choice and first.value == second.value


def test_the_cop_and_the_thief_read_one_value_from_opposite_sides() -> None:
    """Zero-sum: the cop's best reply minimises exactly what the thief maximises."""
    thief_root = position(thief=(3, 3), cop=(1, 3), to_move=THIEF)
    thief_result = _searcher().search(thief_root, budget_seconds=GENEROUS, max_depth=2)
    cop_root = thief_result.choice
    cop_result = _searcher().search(cop_root, budget_seconds=GENEROUS, max_depth=1)
    assert cop_result.value <= thief_result.value + 1e-9
    assert abs(cop_result.value) < INFINITY


def test_a_terminal_root_is_refused() -> None:
    over = position(to_move=COP, captured=True)
    with pytest.raises(ValueError, match="already over"):
        _searcher().search(over, budget_seconds=GENEROUS, max_depth=1)


def test_a_depth_below_one_is_refused() -> None:
    with pytest.raises(ValueError, match="max_depth"):
        _searcher().search(position(), budget_seconds=GENEROUS, max_depth=0)


def test_the_node_count_grows_with_depth() -> None:
    root = position()
    shallow = _searcher().search(root, budget_seconds=GENEROUS, max_depth=1)
    deeper = _searcher().search(root, budget_seconds=GENEROUS, max_depth=3)
    assert deeper.nodes > shallow.nodes and deeper.depth == 3


def test_capturing_children_are_ordered_first_for_the_cop() -> None:
    """Move ordering is what makes alpha-beta cut: the ending leads for the side it pays."""
    root = position(thief=(0, 1), cop=(0, 0), to_move=COP)
    ordered = _searcher()._ordered(root)  # noqa: SLF001 (the ordering is the contract)
    assert ordered[0].captured and not ordered[-1].captured
