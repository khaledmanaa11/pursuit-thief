"""`run_brain`'s Regime-A path: a known rival cell is handed to the brain EXACTLY.

On the reference wire the rival has already acted when we decide, so the adapter's own
Regime-A pipeline (collapse, predict one joint turn ahead, sample) would turn a fact into a
guess. The bridge therefore collapses the belief map onto the cell -- so the hint planner
still reads the truth -- and calls the WRAPPED brain with the exact state, skipping the
adapter's sampling. A raw brain simply gets the exact state. Without a known cell the old
Regime-B path is untouched, which `test_bridge_actions.py` continues to prove.
"""

from __future__ import annotations

import pytest

from pursuit.kit.bridge_actions import run_brain
from pursuit.shared.state import GameState
from tests.unit.kit.bridge_fakes import FakeAdapter, FakeRawBrain, decision

OWN = (3, 3)
GUESS = (0, 0)
KNOWN = (5, 2)
STATE = GameState(cop=OWN, thief=GUESS, barriers=frozenset({(0, 1)}), barriers_placed=2, turn=4)


def _run(brain, **overrides):
    kwargs = {
        "state": STATE, "inference": None, "own_cell": OWN, "estimate": GUESS, "step": 4,
        "barriers_placed": 2, "scent_field": object(), "rules": None,
        "rival_cell": KNOWN, "opponent": "thief",
    }
    kwargs.update(overrides)
    return run_brain(brain, **kwargs)


def test_an_adapter_is_bypassed_and_its_inner_brain_sees_the_exact_cell() -> None:
    brain = FakeAdapter(decision((2, 3)))
    assert _run(brain).move == (2, 3)
    assert brain.calls == []  # the sampling pipeline never ran
    obs, state = brain.brain.calls[0]
    assert obs.target_cell == KNOWN and obs.own_cell == OWN
    assert state.thief == KNOWN and state.cop == OWN
    assert (state.barriers_placed, state.turn) == (2, 4)


def test_the_belief_map_is_collapsed_onto_the_known_cell() -> None:
    """The hint planner reads the map, so it must hold the truth the brain played on."""
    brain = FakeAdapter(decision(OWN))
    _run(brain)
    assert brain.belief.argmax() == KNOWN
    posterior = brain.belief.posterior()
    assert posterior[KNOWN[0]][KNOWN[1]] == 1.0


def test_a_raw_brain_gets_the_exact_state_too() -> None:
    brain = FakeRawBrain(decision(OWN))
    _run(brain)
    obs, state = brain.calls[0]
    assert obs.target_cell == KNOWN and state.thief == KNOWN


def test_the_cop_seat_is_what_the_thief_overwrites() -> None:
    """`opponent` names the seat the known cell belongs to -- never inferred from the state."""
    brain = FakeRawBrain(decision(OWN))
    thief_state = GameState(cop=GUESS, thief=OWN, barriers=frozenset(), barriers_placed=0, turn=1)
    _run(brain, state=thief_state, opponent="cop")
    _, state = brain.calls[0]
    assert state.cop == KNOWN and state.thief == OWN


def test_a_known_cell_without_its_seat_is_refused() -> None:
    with pytest.raises(ValueError, match="seat"):
        _run(FakeRawBrain(decision(OWN)), opponent=None)
    with pytest.raises(ValueError, match="seat"):
        _run(FakeRawBrain(decision(OWN)), opponent="referee")


def test_a_known_cell_off_the_board_is_refused_by_the_map() -> None:
    with pytest.raises(ValueError, match="outside"):
        _run(FakeAdapter(decision(OWN)), rival_cell=(7, 7))


def test_without_a_known_cell_the_adapter_plays_regime_b_as_before() -> None:
    brain = FakeAdapter(decision((2, 3)))
    _run(brain, rival_cell=None, opponent=None)
    assert brain.calls[0]["known_cell"] is None
    assert brain.brain.calls == []
