"""training/kit_policies.py: the kit's sparring brains re-implemented, and the BrainBase adapter.

What this file proves. The three ports read the rival's SMELL GRID and score what the kit
scores, with the kit's own tie-break (the move's wire name, ascending) -- so a greedy thief
with nothing to smell steps MOVE:E, a greedy cop walls a hot cell that is next door, and a
random cop never hands the thief a barrier. `BrainPolicy` shows a `BrainBase` the state it
expects (1-based turn, quota minus what is left) and maps its Decision onto an offered
child, counting every fallback rather than hiding one.
"""

from __future__ import annotations

import random

import pytest

from pursuit.constants import MoveSource
from pursuit.strategy.base import Decision
from pursuit.strategy.kitgame import COP, THIEF, KitPosition, barrier_placed, opening
from tests.unit.training.kit_fixtures import BARRIER_QUOTA, COP_START, RULES, START, view_of
from training.kit_policies import (
    BrainPolicy,
    GreedyChase,
    GreedyEvade,
    RandomWalk,
    exits,
    moved_to,
    token_of,
)

FRESH = 0.8  # 0.9 emitted, one 0.1 decay (docs/PARAMETERS.md Table 16)
ADJACENT = opening(RULES, thief_start=(0, 1), cop_start=COP_START, quota=BARRIER_QUOTA)
RNG = random.Random(1)


def _cop_view(pos: KitPosition, smell=None):
    """The cop's view after the thief has moved: same cells, cop to move."""
    return view_of(KitPosition(thief=pos.thief, cop=pos.cop, barriers=pos.barriers,
                               barriers_left=pos.barriers_left, step=pos.step + 1, to_move=COP),
                   smell=smell)


def _manhattan(a, b) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def test_moved_to_token_of_and_exits_describe_a_child() -> None:
    view = view_of(START)
    north = next(c for c in view.legal if c.thief == (2, 3))
    assert moved_to(view, north) == (2, 3) and token_of(view, north) == "MOVE:N"
    assert exits(view, (3, 3)) == 4 and exits(view, (0, 0)) == 2


def test_token_of_a_barrier_child_is_stay() -> None:
    view = _cop_view(ADJACENT)
    wall = next(c for c in view.legal if barrier_placed(view.pos, c) is not None)
    assert token_of(view, wall) == "STAY"


def test_greedy_evade_with_nothing_to_smell_steps_east_by_tie_break() -> None:
    """Every step keeps four exits, so the kit's name order decides: MOVE:E."""
    assert GreedyEvade().decide(view_of(START), RNG).thief == (3, 4)


def test_greedy_evade_walks_away_from_the_threat() -> None:
    child = GreedyEvade().decide(view_of(START, smell={COP_START: FRESH}), RNG)
    assert _manhattan(child.thief, COP_START) == 7


def test_greedy_chase_walls_a_hot_cell_next_door() -> None:
    view = _cop_view(ADJACENT, smell={(0, 1): FRESH})
    child = GreedyChase().decide(view, RNG)
    assert barrier_placed(view.pos, child) == (0, 1) and child.captured


def test_greedy_chase_closes_the_distance_to_the_hot_cell() -> None:
    view = _cop_view(START, smell={(3, 3): FRESH})
    child = GreedyChase().decide(view, RNG)
    assert child.cop == (0, 1)  # MOVE:E and MOVE:S tie on distance; the name decides


def test_greedy_chase_without_scent_walls_the_sweep_target_next_door() -> None:
    """Step 1's lawnmower target is (0, 1), one step east of the corner -- and the kit's
    cop walls an adjacent target whatever produced it, scent or sweep."""
    view = _cop_view(START)
    child = GreedyChase().decide(view, RNG)
    assert child.cop == COP_START and barrier_placed(view.pos, child) == (0, 1)


def test_random_walk_only_ever_returns_an_offered_child() -> None:
    rng = random.Random(3)
    thief_view, cop_view = view_of(START), _cop_view(START)
    for _ in range(50):
        thief_child = RandomWalk().decide(thief_view, rng)
        assert thief_child in thief_view.legal
        assert barrier_placed(START, thief_child) is None
        assert RandomWalk().decide(cop_view, rng) in cop_view.legal


def test_random_walk_cop_sometimes_walls() -> None:
    rng = random.Random(3)
    view = _cop_view(START)
    walled = [barrier_placed(view.pos, RandomWalk().decide(view, rng)) for _ in range(100)]
    assert any(cell is not None for cell in walled)


class _Scripted:
    """A BrainBase-shaped double returning one Decision and keeping the state it saw."""

    def __init__(self, decision: Decision) -> None:
        self.decision, self.states = decision, []

    def _decide_move(self, obs, state) -> Decision:
        self.states.append((obs, state))
        return self.decision


def _decision(move, barrier=None) -> Decision:
    return Decision(move=move, source=MoveSource.HEURISTIC, barrier=barrier)


def test_brain_policy_shows_the_brain_the_kit_bridges_state_shape(default_params) -> None:
    brain = _Scripted(_decision((2, 3)))
    policy = BrainPolicy(brain, THIEF, default_params)
    child = policy.decide(view_of(START), RNG)
    obs, state = brain.states[0]
    assert (state.turn, state.barriers_placed) == (1, 0)
    assert (obs.own_cell, obs.target_cell) == ((3, 3), (0, 0))
    assert child.thief == (2, 3) and policy.fallbacks == 0


def test_brain_policy_maps_an_illegal_destination_to_the_nearest_step(default_params) -> None:
    policy = BrainPolicy(_Scripted(_decision((0, 3))), THIEF, default_params)
    child = policy.decide(view_of(START), RNG)
    assert child.thief == (2, 3) and policy.fallbacks == 1


def test_brain_policy_maps_a_cop_barrier_onto_the_barrier_child(default_params) -> None:
    policy = BrainPolicy(_Scripted(_decision(COP_START, barrier=(0, 1))), COP, default_params)
    view = _cop_view(ADJACENT)
    child = policy.decide(view, RNG)
    assert barrier_placed(view.pos, child) == (0, 1) and policy.fallbacks == 0


def test_brain_policy_drops_a_barrier_the_kit_did_not_offer_and_counts_it(default_params) -> None:
    policy = BrainPolicy(_Scripted(_decision(COP_START, barrier=(6, 6))), COP, default_params)
    child = policy.decide(_cop_view(START), RNG)
    assert barrier_placed(START, child) is None and child.cop == COP_START
    assert policy.fallbacks == 1


def test_brain_policy_names_itself_after_the_brain_unless_told(default_params) -> None:
    assert BrainPolicy(_Scripted(_decision((3, 3))), THIEF, default_params).name == "_Scripted"
    assert BrainPolicy(_Scripted(_decision((3, 3))), THIEF, default_params, "x").name == "x"


def test_brain_policy_refuses_a_seat_that_is_not_one(default_params) -> None:
    with pytest.raises(ValueError, match="seat"):
        BrainPolicy(_Scripted(_decision((3, 3))), "referee", default_params)
