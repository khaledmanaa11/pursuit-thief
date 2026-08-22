"""One seat's OUTBOUND half-turn: what it seals, what it claims, and what it refuses.

The inbound half is `test_turn_inbound.py` and the whole exchange is played end to end in
`test_turn_loopback.py`. What is pinned HERE is everything a two-peer game would hide -- and
three of these cost real league games:

* the answer we owe rides out **exactly once** (computed and discarded, the cop can never
  learn it captured anyone and a won game settles as a timeout nobody caused);
* the barrier goes down **before** the move it costs, so the `state` sealed for that same step
  already lists it;
* the sealed `intent` is the flag of the sentence actually composed, not a second draw.

`plan_deception` is pinned per test (`turn_fakes.patch_plan`), no provider is reached, and the
clock only moves when a test says so.
"""

from __future__ import annotations

import pytest

from pursuit.kit.board import IllegalMove
from pursuit.kit.outcome import Outcome, Role
from pursuit.shared.deception_types import Intent
from tests.unit.kit.turn_fakes import build_peer, peer_pair, transport_pair


@pytest.fixture
def pair(monkeypatch):
    return peer_pair(monkeypatch)


def test_step_zero_is_sealed_into_our_chain_and_never_transmitted(pair) -> None:
    thief, _ = pair
    payload = thief.seal_step_zero()["payload"]
    assert payload["step"] == 0 and payload["type"] == "system_spec"
    assert payload["group_name"] == "khm-mn17" and payload["num_games_declared"] == 0
    assert len(thief.records) == 1 and not thief.transport.peer.turns


def test_step_zero_refuses_an_undeclared_games_count(monkeypatch) -> None:
    """Rule 38: a null count must stop the run, never be sealed as a quiet zero."""
    thief, _ = peer_pair(monkeypatch)
    peer = build_peer(Role.THIEF, transport_pair()[0], thief.clock, games=None)
    with pytest.raises(TypeError, match="num_games_declared"):
        peer.seal_step_zero()


async def test_a_police_turn_claims_its_own_cell_every_time(pair) -> None:
    _, police = pair
    message = await police.take_turn()
    assert (message.step, message.sender) == (1, "police")
    assert message.capture_claim == [0, 0] and message.win_claim is None
    assert message.commit == police.records[-1]["commit"] and message.smell_grid
    payload = police.records[-1]["payload"]
    assert payload["verdict"] == "moved" and payload["position"] == [0, 0]
    assert payload["move"] == "STAY" and payload["intent"] == Intent.TRUTH.value


async def test_a_thief_turn_carries_no_claim_and_no_barrier(pair) -> None:
    thief, _ = pair
    message = await thief.take_turn()
    assert message.capture_claim is None and message.barrier_placed is None
    assert thief.last_claim is None and message.sender == "thief"


async def test_the_barrier_goes_down_before_the_move_it_costs(monkeypatch) -> None:
    _, police = peer_pair(monkeypatch, barriers={1: (0, 1)})
    message = await police.take_turn()
    payload = police.records[-1]["payload"]
    assert message.barrier_placed == [0, 1] and payload["verdict"] == "placed_barrier"
    assert payload["state"] == "grid=7x7;self=[0, 0];barriers=[[0, 1]]"


async def test_an_illegal_move_from_the_brain_dies_in_this_process(monkeypatch) -> None:
    """Never at an opponent's audit, where it reads as a fabricated log."""
    _, police = peer_pair(monkeypatch, moves=["MOVE:N"])
    with pytest.raises(IllegalMove, match="not legal"):
        await police.take_turn()


async def test_the_sealed_intent_is_the_composed_sentences_own(monkeypatch) -> None:
    """Read by rebuilding the plan and rewinding the shared stream -- so the flag belongs to
    the sentence that was actually sent, and a bluff can never seal itself as truth."""
    peer, _ = peer_pair(monkeypatch, intent=Intent.LIE)
    before = peer.hints.rng.getstate()
    await peer.take_turn()
    assert peer.records[-1]["payload"]["intent"] == Intent.LIE.value
    assert peer.hints.rng.getstate() == before
    assert peer.hints.composed[0]["destination"] == (3, 3)


async def test_the_owed_answer_rides_the_next_message_out_exactly_once(pair) -> None:
    thief, police = pair
    claim = await police.take_turn()
    thief.receive(claim.to_wire())
    assert thief.answer(claim) == {"claim": [0, 0], "caught": False}
    assert (await thief.take_turn()).claim_response == {"claim": [0, 0], "caught": False}
    assert (await thief.take_turn()).claim_response is None


async def test_terminal_message_is_none_when_nothing_is_owed(pair) -> None:
    thief, _ = pair
    await thief.take_turn()
    assert await thief.terminal_message() is None
    assert thief.step == 1


async def test_fail_classifies_a_technical_loss_and_tokens_report_the_gatekeeper(pair) -> None:
    thief, _ = pair
    await thief.take_turn()
    assert thief.tokens()["calls"] == 1 and thief.tokens()["available"] is False
    assert thief.fail("Equivocation: two commits for one step") is Outcome.TECHNICAL_LOSS
    assert thief.outcome is Outcome.TECHNICAL_LOSS and "Equivocation" in thief.note
