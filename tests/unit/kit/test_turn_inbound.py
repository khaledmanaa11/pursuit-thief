"""One seat's INBOUND half-turn: what an arrival is allowed to change, and what it cannot.

Split from `test_turn.py` at the Segal Table 5 150-code-line ceiling, along the seam the peer
itself has: `test_turn.py` covers what we SAY, this file covers what we are TOLD -- the
receiver contract, the obligatory answer, the settlement switch and the audit exchange.

Two refusals here are the expensive ones. A barrier from the thief would enter a board both
sides must agree on and no gate on either side would report the divergence; and a malformed
arrival must change NOTHING, because a scent field or a hint absorbed from a message we then
refuse is state neither peer can reconcile at the audit.
"""

from __future__ import annotations

import pytest

from pursuit.kit.inbox import ProtocolViolation
from pursuit.kit.messages import WireRefusal
from pursuit.kit.outcome import Outcome
from pursuit.shared.inference import NO_EVIDENCE, Inference, Region
from tests.unit.kit.turn_fakes import peer_pair

READING = Inference(region=Region.NORTH, confidence=0.5, raw_text="up north")


@pytest.fixture
def pair(monkeypatch):
    return peer_pair(monkeypatch)


async def test_only_the_thief_answers_and_a_junk_claim_is_refused(pair) -> None:
    thief, police = pair
    claim = await police.take_turn()
    assert police.answer(claim) is None
    claim.capture_claim = [1]
    with pytest.raises(ValueError, match="row, col"):
        thief.answer(claim)


async def test_receive_applies_the_barrier_the_scent_and_the_hint(monkeypatch) -> None:
    thief, police = peer_pair(monkeypatch, barriers={1: (0, 1)}, text="up north")
    applied = thief.receive((await police.take_turn()).to_wire())
    assert [msg.step for msg in applied] == [1] and thief.last_hint == "up north"
    assert (0, 1) in thief.engine.barriers and thief.engine.rival_scent


async def test_a_duplicate_arrival_is_absorbed_and_applied_nowhere(pair) -> None:
    """At-least-once delivery: a correct client retries, so the second copy is by design."""
    thief, police = pair
    raw = (await police.take_turn()).to_wire()
    assert len(thief.receive(raw)) == 1
    assert thief.receive(raw) == [] and thief.inbox.absorbed == 1


async def test_a_thief_sent_barrier_is_refused_loudly(pair) -> None:
    thief, police = pair
    raw = (await thief.take_turn()).to_wire()
    raw["barrier_placed"] = [1, 1]
    with pytest.raises(ProtocolViolation, match="only the cop places barriers"):
        police.receive(raw)
    assert police.engine.barriers == set()


async def test_a_malformed_arrival_changes_no_state(pair) -> None:
    thief, police = pair
    raw = (await thief.take_turn()).to_wire()
    raw["commit"] = raw["commit"].upper()
    with pytest.raises(WireRefusal, match="commit"):
        police.receive(raw)
    assert police.engine.rival_scent == {} and police.last_hint is None


async def test_a_decoded_hint_reaches_the_next_decision(pair) -> None:
    thief, police = pair
    thief.hints.inference = READING
    thief.receive((await police.take_turn()).to_wire())
    assert await thief.decode_last_hint() is READING
    assert thief.hints.decoded == [("quiet by the docks", 0)]
    await thief.take_turn()
    assert thief.brain.calls[-1]["inference"] is READING


async def test_a_silent_opponent_decodes_to_no_evidence(pair) -> None:
    _, police = pair
    police.hints.inference = NO_EVIDENCE
    assert await police.decode_last_hint() is NO_EVIDENCE
    assert police.hints.decoded == [("", 0)]


async def test_adjudicating_a_settlement_records_it_for_the_audit(pair) -> None:
    thief, police = pair
    message = await thief.take_turn()
    police.receive(message.to_wire())
    message.claim_response = {"claim": [5, 5], "caught": True}
    assert police.adjudicate(message, None) is Outcome.CAPTURE
    assert police.outcome is Outcome.CAPTURE
    assert police.settled.conceded == {"claim": [5, 5], "caught": True}


async def test_a_turn_that_settles_nothing_leaves_the_peer_playing(pair) -> None:
    thief, police = pair
    message = await thief.take_turn()
    police.receive(message.to_wire())
    assert police.adjudicate(message, None) is None
    assert police.outcome is None and police.settled.answered_at is None


async def test_the_reveal_and_its_verdict_are_deliberately_split(pair) -> None:
    """Send-then-poll in one call makes whoever goes first record a skipped audit against an
    inbox the other has not written to yet."""
    thief, police = pair
    thief.seal_step_zero()
    assert police.verify_audit_if_ready() is None
    payload = await thief.send_audit("capture")
    assert payload.sender == "thief" and payload.records is thief.records
    result = police.verify_audit_if_ready()
    assert result is not None and result.passed


async def test_a_reveal_that_is_not_an_audit_payload_is_refused(pair) -> None:
    thief, police = pair
    await thief.transport.send_audit({"sender": "thief", "result_claim": "capture"})
    with pytest.raises(WireRefusal, match="records"):
        police.verify_audit_if_ready()
