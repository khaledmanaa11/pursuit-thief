"""The bridge's Regime-A half: when the wire gives the rival's cell away, the brain gets it.

Two readings, one per seat. The cop reads the thief's FRESH smell argmax (the emitting cell
is the only one at 0.8 after the single pre-transmission decay); the thief reads the cop's
`capture_claim`, which names the cop's own cell every police turn. Either way the adapter's
sampling pipeline is bypassed, its belief map is collapsed onto the cell, and the wrapped
brain is handed the exact state -- and a stale grid with no claim drops back to Regime B.
"""

from __future__ import annotations

import random

import pytest

from pursuit.kit import brain_bridge as module
from pursuit.kit.brain_bridge import BrainBridge
from pursuit.kit.bridge_physics import STAY
from tests.unit.kit.bridge_fakes import (
    BOARD_SIZE,
    SCENT_DECAY,
    SCENT_SOURCE,
    FakeAdapter,
    FakeRawBrain,
    decision,
    fake_cfg,
    fake_language,
)

OWN = (3, 3)
LEGAL = ("MOVE:N", "MOVE:S", "MOVE:E", "MOVE:W", STAY)
HOT = (5, 2)
FRESH = {HOT: 0.8, (5, 3): 0.5}
STALE = {HOT: 0.7, (5, 3): 0.4}
CLAIM = (0, 4)


@pytest.fixture
def bridge(monkeypatch):
    def build(brain, role: str = "police"):
        monkeypatch.setattr(module, "build_turn_collaborators",
                            lambda cfg, **kw: (brain, object(), fake_language()))
        return BrainBridge(fake_cfg(), role, BOARD_SIZE, random.Random(17))

    return build


def _decide(obj, **overrides):
    kwargs = {"step": 4, "own_cell": OWN, "barriers": frozenset(), "barriers_placed": 0,
              "legal_tokens": LEGAL, "barrier_targets": (), "rival_smell": dict(FRESH),
              "inference": None}
    kwargs.update(overrides)
    return obj.decide(**kwargs)


def test_the_fresh_reading_is_derived_from_the_configured_scent_terms(bridge) -> None:
    """0.9 emitted minus one 0.1 decay -- never a literal in the bridge."""
    assert bridge(FakeAdapter(decision(OWN))).fresh == round(SCENT_SOURCE - SCENT_DECAY, 3)


def test_the_cop_reads_the_thiefs_fresh_cell_and_bypasses_the_adapter(bridge) -> None:
    brain = FakeAdapter(decision((2, 3)))
    obj = bridge(brain)
    assert _decide(obj) == ("MOVE:N", None)
    assert brain.calls == []
    obs, state = brain.brain.calls[0]
    assert obs.target_cell == HOT and state.thief == HOT and state.cop == OWN


def test_the_exact_state_is_what_the_hint_bridge_is_left(bridge) -> None:
    obj = bridge(FakeAdapter(decision(OWN)))
    _decide(obj)
    assert obj.last_state.thief == HOT and obj.last_state.cop == OWN


def test_the_belief_map_is_collapsed_onto_the_fresh_cell(bridge) -> None:
    obj = bridge(FakeAdapter(decision(OWN)))
    _decide(obj)
    assert obj.belief.argmax() == HOT
    assert obj.belief.posterior()[HOT[0]][HOT[1]] == 1.0


def test_a_raw_cop_brain_is_aimed_at_the_fresh_cell(bridge) -> None:
    brain = FakeRawBrain(decision(OWN))
    _decide(bridge(brain))
    obs, state = brain.calls[0]
    assert obs.target_cell == HOT and state.thief == HOT


def test_the_thief_reads_the_cops_claim_even_over_a_stale_grid(bridge) -> None:
    brain = FakeAdapter(decision((4, 3)))
    obj = bridge(brain, role="thief")
    assert _decide(obj, rival_smell=dict(STALE), rival_claim=CLAIM) == ("MOVE:S", None)
    assert brain.calls == []
    obs, state = brain.brain.calls[0]
    assert obs.target_cell == CLAIM and state.cop == CLAIM and state.thief == OWN


def test_the_thief_without_a_claim_reads_the_cops_fresh_trail(bridge) -> None:
    brain = FakeRawBrain(decision(OWN))
    _decide(bridge(brain, role="thief"))
    _, state = brain.calls[0]
    assert state.cop == HOT


def test_a_stale_grid_and_no_claim_is_regime_b(bridge) -> None:
    """The old path, untouched: the adapter samples, `known_cell` is None."""
    brain = FakeAdapter(decision(OWN))
    obj = bridge(brain, role="thief")
    _decide(obj, rival_smell=dict(STALE))
    assert brain.calls[0]["known_cell"] is None
    assert brain.brain.calls == []


def test_the_cop_seat_ignores_a_claim(bridge) -> None:
    """Only the police claims; a claim reaching the cop seat is not evidence about the thief."""
    brain = FakeRawBrain(decision(OWN))
    _decide(bridge(brain), rival_smell=dict(STALE), rival_claim=CLAIM)
    obs, _ = brain.calls[0]
    assert obs.target_cell == HOT  # the stale argmax, as Regime B's estimate


def test_a_claim_off_the_board_is_refused_by_the_map(bridge) -> None:
    with pytest.raises(ValueError, match="outside"):
        _decide(bridge(FakeAdapter(decision(OWN)), role="thief"),
                rival_claim=(BOARD_SIZE, 0))
