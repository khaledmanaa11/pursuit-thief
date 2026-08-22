"""Running the brain, and speaking the kit's wire -- both without a config tree.

Every adaptation is COUNTED, and that is what most of these cases assert: an
agent quietly falling back every turn is playing a different policy from the
one that was tested, and `WireAction` is where that becomes visible.
"""

from __future__ import annotations

import pytest

from pursuit.kit.bridge_actions import WireAction, run_brain, to_wire
from pursuit.kit.bridge_physics import STAY
from pursuit.shared.inference import NO_EVIDENCE, Inference, Region
from pursuit.shared.state import GameState
from tests.unit.kit.bridge_fakes import FakeAdapter, FakeRawBrain, decision

OWN = (3, 3)
LEGAL = ("MOVE:N", "MOVE:S", "MOVE:E", "MOVE:W", STAY)
TARGETS = ((2, 3), (4, 3))
STATE = GameState(cop=OWN, thief=(0, 0), barriers=frozenset(), barriers_placed=0, turn=4)
FIELD = object()
RULES = object()


def _run(brain, inference=None):
    return run_brain(
        brain, state=STATE, inference=inference, own_cell=OWN, estimate=(0, 0),
        step=4, barriers_placed=2, scent_field=FIELD, rules=RULES,
    )


def test_an_adapter_is_always_called_in_regime_b() -> None:
    """The kit transmits no rival position, so `known_cell=None` is not a
    degraded mode here -- it is the only mode the wire shape admits."""
    brain = FakeAdapter(decision((2, 3)))
    assert _run(brain).move == (2, 3)
    call = brain.calls[0]
    assert call["known_cell"] is None
    assert call["state"] is STATE and call["field"] is FIELD and call["rules"] is RULES


def test_a_missing_inference_reaches_the_adapter_as_no_evidence() -> None:
    """`decide` has no default for it, and None is not an `Inference`."""
    brain = FakeAdapter(decision((2, 3)))
    _run(brain, inference=None)
    assert brain.calls[0]["inference"] is NO_EVIDENCE


def test_a_supplied_inference_is_passed_through_untouched() -> None:
    brain = FakeAdapter(decision((2, 3)))
    inference = Inference(region=Region.NORTH, confidence=0.5, raw_text="up north")
    _run(brain, inference=inference)
    assert brain.calls[0]["inference"] is inference


def test_a_raw_brain_is_driven_through_its_own_observation_seam() -> None:
    """`target_cell` is OUR ESTIMATE, never a rival truth the wire never sent."""
    brain = FakeRawBrain(decision((3, 4)))
    assert _run(brain).move == (3, 4)
    obs, state = brain.calls[0]
    assert (obs.own_cell, obs.target_cell) == (OWN, (0, 0))
    assert (obs.barriers_used, obs.turn_index) == (2, 4)
    assert state is STATE


def test_a_legal_move_crosses_the_wire_unchanged() -> None:
    action = to_wire(
        decision((2, 3)), role="cop", own_cell=OWN, legal_tokens=LEGAL, barrier_targets=(),
    )
    assert action == WireAction(token="MOVE:N", barrier=None)


def test_an_illegal_move_falls_back_to_the_nearest_legal_token_and_is_counted() -> None:
    """A diagonal is not a kit move; the closest legal landing wins instead."""
    action = to_wire(
        decision((2, 4)), role="cop", own_cell=OWN, legal_tokens=("MOVE:E", STAY),
        barrier_targets=(),
    )
    assert (action.token, action.fallbacks) == ("MOVE:E", 1)


def test_a_move_the_kit_has_since_blocked_falls_back_to_standing_still() -> None:
    """Our own cell is one step from any blocked NEIGHBOUR and every other
    legal step is two, so STAY genuinely IS the nearest landing here -- the
    tie-break that prefers a step only decides between EQUAL distances."""
    action = to_wire(
        decision((2, 3)), role="cop", own_cell=OWN, legal_tokens=("MOVE:S", STAY),
        barrier_targets=(),
    )
    assert (action.token, action.fallbacks) == (STAY, 1)


def test_a_cops_barrier_on_an_offered_target_is_kept() -> None:
    action = to_wire(
        decision(OWN, barrier=(2, 3)), role="cop", own_cell=OWN, legal_tokens=LEGAL,
        barrier_targets=TARGETS,
    )
    assert action == WireAction(token=STAY, barrier=(2, 3))


def test_a_barrier_outside_the_offered_targets_is_dropped_and_counted() -> None:
    """The kit engine is the physics authority; arguing with it returns
    `IllegalMove` on arrival."""
    action = to_wire(
        decision(OWN, barrier=(6, 6)), role="cop", own_cell=OWN, legal_tokens=LEGAL,
        barrier_targets=TARGETS,
    )
    assert (action.barrier, action.dropped_barriers) == (None, 1)


def test_an_exhausted_quota_offers_no_targets_and_drops_the_barrier() -> None:
    action = to_wire(
        decision(OWN, barrier=(2, 3)), role="cop", own_cell=OWN, legal_tokens=LEGAL,
        barrier_targets=(),
    )
    assert (action.barrier, action.dropped_barriers) == (None, 1)


def test_a_thief_never_places_a_barrier() -> None:
    action = to_wire(
        decision(OWN, barrier=(2, 3)), role="thief", own_cell=OWN, legal_tokens=LEGAL,
        barrier_targets=TARGETS,
    )
    assert (action.barrier, action.dropped_barriers) == (None, 1)


def test_a_barrier_forces_stay_over_a_move_and_counts_the_adaptation() -> None:
    """Fact sheet D Sec1.3 rule 2: a barrier is placed only in a turn that
    forgoes movement."""
    action = to_wire(
        decision((2, 3), barrier=(4, 3)), role="cop", own_cell=OWN, legal_tokens=LEGAL,
        barrier_targets=TARGETS,
    )
    assert action == WireAction(token=STAY, barrier=(4, 3), fallbacks=1)


def test_to_wire_refuses_an_empty_legal_offer() -> None:
    with pytest.raises(ValueError, match="no legal move token"):
        to_wire(decision(OWN), role="cop", own_cell=OWN, legal_tokens=(), barrier_targets=())


def test_wire_action_counts_are_per_call_deltas_not_totals() -> None:
    assert WireAction(token=STAY, barrier=None).fallbacks == 0
    with pytest.raises(AttributeError):
        WireAction(token=STAY, barrier=None).fallbacks = 3
