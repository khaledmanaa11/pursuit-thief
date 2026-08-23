"""The cop's `capture_claim` is stashed on arrival and handed to the brain on our turn.

Fact sheet D §3.2: the reference cop claims its OWN current cell on every police turn, so
the claim is the one piece of rival position the wire gives the thief outright. The inbound
reader remembers it beside the barrier and the scent (`turn_adjudicate.observe_claim`), and
`turn_transport.choose_action` passes it to `BrainBridge.decide` as `rival_claim`. A claim
off the board is evidence of a broken opponent, not a rule to enforce: logged and ignored.
"""

from __future__ import annotations

import logging

import pytest

from pursuit.kit.deadlines import FakeClock
from pursuit.kit.inbox import Inbox
from pursuit.kit.outcome import Role
from pursuit.kit.turn_adjudicate import apply_inbound, observe_claim
from pursuit.kit.turn_transport import build_engine
from tests.unit.kit.turn_fakes import CFG, TERMS, build_peer, patch_plan, transport_pair

COMMIT = "0" * 64


def _raw(step: int, claim) -> dict:
    return {"step": step, "sender": Role.POLICE.value, "commit": COMMIT, "hint": "",
            "smell_grid": {"0,1": 0.8}, "timestamp": "2026-08-23T07:00:00+00:00",
            "barrier_placed": None, "capture_claim": claim, "claim_response": None,
            "win_claim": None}


def test_a_fresh_engine_holds_no_claim() -> None:
    assert build_engine(CFG, Role.THIEF).rival_claim is None


def test_observe_claim_remembers_the_claimed_cell_as_a_tuple() -> None:
    engine = build_engine(CFG, Role.THIEF)
    observe_claim(engine, [0, 1])
    assert engine.rival_claim == (0, 1)


def test_a_later_claim_replaces_the_earlier_one() -> None:
    engine = build_engine(CFG, Role.THIEF)
    observe_claim(engine, [0, 1])
    observe_claim(engine, [1, 1])
    assert engine.rival_claim == (1, 1)


def test_no_claim_leaves_the_last_one_standing() -> None:
    engine = build_engine(CFG, Role.THIEF)
    observe_claim(engine, [0, 1])
    observe_claim(engine, None)
    assert engine.rival_claim == (0, 1)


def test_a_claim_off_the_board_is_logged_and_ignored(caplog) -> None:
    engine = build_engine(CFG, Role.THIEF)
    observe_claim(engine, [0, 1])
    with caplog.at_level(logging.WARNING, logger="pursuit.kit.turn_adjudicate"):
        observe_claim(engine, [TERMS.board_size, 0])
    assert engine.rival_claim == (0, 1)
    assert "off the board" in caplog.text


def test_apply_inbound_stashes_the_claim_beside_the_scent() -> None:
    engine = build_engine(CFG, Role.THIEF)
    inbox = Inbox(window=4)
    applied, _ = apply_inbound(inbox, engine, _raw(1, [0, 1]),
                               hint_max_words=TERMS.hint_max_words, cap_noted=False)
    assert [m.step for m in applied] == [1]
    assert engine.rival_claim == (0, 1)
    assert engine.rival_scent == {"0,1": 0.8}


def test_apply_inbound_with_a_null_claim_keeps_the_last_claim() -> None:
    engine = build_engine(CFG, Role.THIEF)
    inbox = Inbox(window=4)
    apply_inbound(inbox, engine, _raw(1, [0, 1]), hint_max_words=TERMS.hint_max_words,
                  cap_noted=False)
    apply_inbound(inbox, engine, _raw(2, None), hint_max_words=TERMS.hint_max_words,
                  cap_noted=False)
    assert engine.rival_claim == (0, 1)


@pytest.mark.asyncio
async def test_choose_action_hands_the_claim_to_the_brain(monkeypatch) -> None:
    patch_plan(monkeypatch)
    one, _ = transport_pair()
    peer = build_peer(Role.THIEF, one, FakeClock())
    peer.engine.rival_claim = (0, 1)
    await peer.take_turn()
    assert peer.brain.calls[0]["claim"] == (0, 1)


@pytest.mark.asyncio
async def test_choose_action_hands_none_before_any_claim_arrived(monkeypatch) -> None:
    patch_plan(monkeypatch)
    one, _ = transport_pair()
    peer = build_peer(Role.THIEF, one, FakeClock())
    await peer.take_turn()
    assert peer.brain.calls[0]["claim"] is None
