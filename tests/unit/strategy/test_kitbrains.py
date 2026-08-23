"""strategy/kitbrains.py: the two search brains behind the `BrainBase` seam.

What this file proves. Each brain plays exactly one seat and refuses the other; it needs
the board ceilings and a positive budget, and the budget comes from `strategy.json`'s
`max_decision_ms` unless training overrides it; `GameState.turn` (the 1-based step being
played) becomes completed moves, clamped at zero; the thief's Decision never carries a
barrier and is always a legal step; the cop's is either a step or `move == own cell` plus
a cell it may wall -- the shape `kit/bridge_actions.to_wire` turns into STAY + barrier.
"""

from __future__ import annotations

import random
from types import SimpleNamespace

import pytest

from pursuit.constants import MoveSource
from pursuit.shared.state import GameState
from pursuit.strategy.base import Observation
from pursuit.strategy.kitbrains import (
    KIT_CHASER_NAME,
    KIT_EVADER_NAME,
    MAX_DEPTH,
    KitChaser,
    KitEvader,
    position_from,
    rules_from,
)
from pursuit.strategy.kitgame import COP, THIEF, KitRules
from tests.unit.strategy.kit_positions import CENTRE, CORNER, QUOTA, RULES

BUDGET_MS = 5.0


def _state(thief=CENTRE, cop=CORNER, barriers=frozenset(), placed=0, turn=1) -> GameState:
    return GameState(cop=cop, thief=thief, barriers=barriers, barriers_placed=placed, turn=turn)


def _obs(state: GameState, seat: str) -> Observation:
    own, target = (state.thief, state.cop) if seat == THIEF else (state.cop, state.thief)
    return Observation(own_cell=own, target_cell=target, blocked_mask=0,
                       barriers_used=state.barriers_placed, turn_index=state.turn)


def _manhattan(a, b) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def test_rules_from_copies_the_three_ceilings(default_params) -> None:
    assert rules_from(default_params) == RULES == KitRules(
        default_params.board_size, default_params.move_ceiling, default_params.survival_threshold)


def test_position_from_reads_the_one_based_turn_as_completed_moves(default_params) -> None:
    pos = position_from(_state(turn=5, placed=3), default_params, THIEF)
    assert (pos.step, pos.barriers_left, pos.to_move) == (4, QUOTA - 3, THIEF)
    assert (pos.thief, pos.cop) == (CENTRE, CORNER)


def test_position_from_clamps_a_zero_turn_and_an_overspent_quota(default_params) -> None:
    pos = position_from(_state(turn=0, placed=QUOTA + 5), default_params, COP)
    assert (pos.step, pos.barriers_left, pos.to_move) == (0, 0, COP)


def test_the_registered_names_are_the_two_seats() -> None:
    assert (KIT_EVADER_NAME, KIT_CHASER_NAME) == ("kit_evader", "kit_chaser")


def test_the_budget_comes_from_max_decision_ms_unless_overridden(default_params) -> None:
    params = SimpleNamespace(max_decision_ms=40)
    assert KitEvader(THIEF, params, default_params).budget_seconds == pytest.approx(0.04)
    assert KitEvader(THIEF, params, default_params, budget_ms=BUDGET_MS).budget_seconds == (
        pytest.approx(BUDGET_MS / 1000.0))


def test_a_brain_without_any_budget_is_refused(default_params) -> None:
    with pytest.raises(ValueError, match="budget"):
        KitEvader(THIEF, None, default_params)
    with pytest.raises(ValueError, match="budget"):
        KitChaser(COP, SimpleNamespace(max_decision_ms=0), default_params)


def test_a_brain_without_game_params_is_refused() -> None:
    with pytest.raises(ValueError, match="game_params"):
        KitEvader(THIEF, None, None, budget_ms=BUDGET_MS)


def test_each_brain_plays_exactly_one_seat(default_params) -> None:
    with pytest.raises(ValueError, match="plays 'thief'"):
        KitEvader(COP, None, default_params, budget_ms=BUDGET_MS)
    with pytest.raises(ValueError, match="plays 'cop'"):
        KitChaser(THIEF, None, default_params, budget_ms=BUDGET_MS)


def test_the_evader_returns_a_legal_step_with_no_barrier(default_params) -> None:
    brain = KitEvader(THIEF, None, default_params, budget_ms=BUDGET_MS, max_depth=2)
    state = _state()
    decision = brain._decide_move(_obs(state, THIEF), state)  # noqa: SLF001 (the seam)
    assert decision.barrier is None and decision.source is MoveSource.SEARCH
    assert _manhattan(decision.move, CENTRE) <= 1
    assert brain.last_result is not None and brain.last_result.depth >= 1


def test_pick_move_is_the_same_decision(default_params) -> None:
    brain = KitEvader(THIEF, None, default_params, budget_ms=BUDGET_MS, max_depth=1)
    state = _state()
    assert brain._pick_move(_obs(state, THIEF), state).move == (  # noqa: SLF001
        brain._decide_move(_obs(state, THIEF), state).move)  # noqa: SLF001


def test_the_chaser_takes_an_adjacent_thief(default_params) -> None:
    """Thief at (0, 1), cop at (0, 0): stepping on (co-location) or walling it (rule 46)."""
    brain = KitChaser(COP, None, default_params, budget_ms=BUDGET_MS, max_depth=2)
    state = _state(thief=(0, 1), cop=CORNER)
    decision = brain._decide_move(_obs(state, COP), state)  # noqa: SLF001
    assert decision.source is MoveSource.SEARCH
    assert decision.move == (0, 1) or (decision.move == CORNER and decision.barrier == (0, 1))


def test_the_chasers_barrier_shape_is_stay_plus_a_cell_it_may_wall(default_params) -> None:
    state = _state(thief=(3, 3), cop=(3, 1))
    brain = KitChaser(COP, None, default_params, budget_ms=BUDGET_MS, max_depth=2)
    decision = brain._decide_move(_obs(state, COP), state)  # noqa: SLF001
    if decision.barrier is not None:
        assert decision.move == state.cop and _manhattan(decision.barrier, state.cop) <= 1
    else:
        assert _manhattan(decision.move, state.cop) <= 1


def test_seed_reseeds_the_tie_break_stream(default_params) -> None:
    brain = KitEvader(THIEF, None, default_params, budget_ms=BUDGET_MS)
    brain.seed(3)
    assert brain.searcher.rng.random() == random.Random(3).random()


def test_the_default_depth_ceiling_is_the_module_constant(default_params) -> None:
    assert KitEvader(THIEF, None, default_params, budget_ms=BUDGET_MS).max_depth == MAX_DEPTH
