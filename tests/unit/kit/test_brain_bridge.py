"""Our strategy layer behind the kit's observation -- the Regime-B half.

`build_turn_collaborators` is monkeypatched out in every case: this module is
about what the BRIDGE does with a brain, not about which brain the config
tree builds, and the real call loads providers and a registry.

Every grid here is STALE (its maximum sits below the fresh-emission reading of
0.8), so the wire gives no exact rival cell and the bridge plays Regime B, the
path these cases have always pinned. The Regime-A half -- a fresh grid, or the
cop's claim -- is `test_brain_bridge_regime.py`, and WHICH mover the config
selects is `test_brain_bridge_build.py`.
"""

from __future__ import annotations

import random

import pytest

from pursuit.kit import brain_bridge as module
from pursuit.kit.brain_bridge import BrainBridge
from pursuit.kit.bridge_physics import STAY
from tests.unit.kit.bridge_fakes import (
    BOARD_SIZE,
    SCENT_WEIGHT,
    FakeAdapter,
    FakeRawBrain,
    decision,
    fake_cfg,
    fake_language,
)

OWN = (3, 3)
LEGAL = ("MOVE:N", "MOVE:S", "MOVE:E", "MOVE:W", STAY)
TARGETS = ((2, 3), (4, 3))
HOT = (5, 2)
#: One decay older than fresh (0.8): evidence about where the rival STOOD, not a position.
SMELL = {HOT: 0.7, (5, 3): 0.4}


@pytest.fixture
def bridge(monkeypatch):
    """A police-seat bridge over a `FakeAdapter`, with a factory for others."""

    def build(brain, role: str = "police", board_size: int = BOARD_SIZE, cfg=None):
        monkeypatch.setattr(
            module, "build_turn_collaborators",
            lambda cfg, **kw: (brain, object(), fake_language()),
        )
        return BrainBridge(cfg if cfg is not None else fake_cfg(), role, board_size,
                           random.Random(17))

    return build


def _decide(bridge_obj, **overrides):
    """One half-turn's observation; the brain's answer is set on the fake."""
    kwargs = {
        "step": 4, "own_cell": OWN, "barriers": frozenset({(0, 1)}), "barriers_placed": 2,
        "legal_tokens": LEGAL, "barrier_targets": TARGETS, "rival_smell": dict(SMELL),
        "inference": None,
    }
    kwargs.update(overrides)
    return bridge_obj.decide(**kwargs)


@pytest.mark.parametrize(("role", "seat"), [("police", "cop"), ("cop", "cop"), ("thief", "thief")])
def test_the_bridge_plays_one_named_seat(bridge, role: str, seat: str) -> None:
    assert bridge(FakeAdapter(decision(OWN)), role=role).role == seat


def test_a_board_size_that_disagrees_with_game_params_is_refused(bridge) -> None:
    """The kit's signed `terms.board_size` and ours must be ONE number, or
    every legality check answers for a different board from the one played."""
    with pytest.raises(ValueError, match="board_size"):
        bridge(FakeAdapter(decision(OWN)), board_size=BOARD_SIZE + 1)


def test_an_adapter_exposes_its_belief_and_the_wrapped_brains_weights(bridge) -> None:
    obj = bridge(FakeAdapter(decision(OWN)))
    assert obj.adapter is obj.brain
    assert obj.belief is obj.brain.belief
    assert obj.weights == (1.0, 2.0)


def test_a_raw_brain_has_no_belief_map(bridge) -> None:
    obj = bridge(FakeRawBrain(decision(OWN)))
    assert obj.adapter is None and obj.belief is None
    assert obj.weights == (1.0, 2.0)


def test_decide_calls_the_adapter_in_regime_b_with_our_own_cell_real(bridge) -> None:
    """Rule 2/9 are structural here: the opponent's seat carries our own
    estimate, and `known_cell=None` means no truth ever arrives."""
    brain = FakeAdapter(decision((2, 3)))
    obj = bridge(brain)
    assert _decide(obj) == ("MOVE:N", None)
    call = brain.calls[0]
    assert call["known_cell"] is None
    assert call["state"].cop == OWN
    assert call["state"].thief != OWN
    assert (call["state"].barriers_placed, call["state"].turn) == (2, 4)


def test_decide_leaves_the_state_it_built_for_the_hint_bridge(bridge) -> None:
    obj = bridge(FakeAdapter(decision(OWN)))
    _decide(obj)
    assert obj.last_state is not None and obj.last_state.cop == OWN


def test_folding_the_smell_grid_moves_the_argmax_to_the_hottest_cell(bridge) -> None:
    """The inbound grid REPLACES the rival field wholesale, so it is evidence
    about where the rival stood -- folded before `decide()` so the adapter's
    own predict carries it forward one joint turn."""
    obj = bridge(FakeAdapter(decision(OWN)))
    assert obj.belief.argmax() == (0, 0)  # a fresh uniform prior
    _decide(obj)
    assert obj.belief.argmax() == HOT


def test_folding_never_zeroes_a_cell(bridge) -> None:
    obj = bridge(FakeAdapter(decision(OWN)))
    _decide(obj)
    assert min(p for row in obj.belief.posterior() for p in row) > 0.0


def test_an_empty_smell_grid_is_an_exact_no_op(bridge) -> None:
    obj = bridge(FakeAdapter(decision(OWN)))
    before = obj.belief.posterior()
    _decide(obj, rival_smell={})
    assert obj.belief.posterior() == before


def test_a_raw_brain_is_aimed_at_the_hottest_smelled_cell(bridge) -> None:
    """No belief map to read, so the grid itself is the only rival evidence."""
    brain = FakeRawBrain(decision(OWN))
    _decide(bridge(brain))
    assert brain.calls[0][0].target_cell == HOT


def test_a_raw_brain_with_no_smell_at_all_is_aimed_at_our_own_cell(bridge) -> None:
    """The one cell we are certain is on the board and is not a barrier."""
    brain = FakeRawBrain(decision(OWN))
    _decide(bridge(brain), rival_smell={})
    assert brain.calls[0][0].target_cell == OWN


def test_an_illegal_brain_move_falls_back_and_the_bridge_counts_it(bridge) -> None:
    obj = bridge(FakeAdapter(decision((2, 4))))
    token, barrier = _decide(obj, legal_tokens=("MOVE:E", STAY))
    assert (token, barrier) == ("MOVE:E", None)
    assert obj.fallbacks == 1
    _decide(obj, legal_tokens=("MOVE:E", STAY))
    assert obj.fallbacks == 2


def test_a_barrier_the_kit_did_not_offer_is_dropped_and_counted(bridge) -> None:
    obj = bridge(FakeAdapter(decision(OWN, barrier=(6, 6))))
    assert _decide(obj) == (STAY, None)
    assert obj.dropped_barriers == 1


def test_an_offered_barrier_survives_to_the_wire(bridge) -> None:
    obj = bridge(FakeAdapter(decision(OWN, barrier=(4, 3))))
    assert _decide(obj) == (STAY, (4, 3))
    assert obj.dropped_barriers == 0


def test_the_configured_scent_weight_is_the_one_used(bridge) -> None:
    """Never a literal in the bridge: `belief.json` owns the weighting."""
    obj = bridge(FakeAdapter(decision(OWN)))
    assert obj.cfg.belief.scent_weight == SCENT_WEIGHT
    _decide(obj, rival_smell={HOT: 0.5})
    posterior = obj.belief.posterior()
    others = BOARD_SIZE * BOARD_SIZE - 1
    assert posterior[HOT[0]][HOT[1]] == pytest.approx(
        (1.0 + SCENT_WEIGHT) / (1.0 + SCENT_WEIGHT + others)
    )
