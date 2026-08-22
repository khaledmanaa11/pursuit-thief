"""Two peers, one in-memory wire, whole sub-games -- the kit's own step loop.

THE THIEF MOVES FIRST. That order is the reference implementation's and is not covered by the
`wire_shape` lock; a peer that plays police-first deadlocks after a fully successful handshake,
each side blaming the other. The loop below is `sparring/series.py::_play_sub_game` adapted to
an async transport, with `netplay`'s terminal delivery folded in -- because a settled seat that
returns without delivering what it owes leaves the cop waiting out its budget and the two peers
describing one game two ways, which is the shape App. E rule 35 zeroes on BOTH teams.

Each scenario is scripted: the cop walks a fixed path, the thief stands still, so the ending is
the one under test rather than whatever a strategy happened to produce.
"""

from __future__ import annotations

from pursuit.kit.outcome import Outcome
from tests.unit.kit.turn_fakes import TERMS, peer_pair

SOUTH, EAST = "MOVE:S", "MOVE:E"
#: The cop's walk from `cop_start` onto `thief_start` -- co-location, answered honestly.
CHASE = [SOUTH, SOUTH, SOUTH, EAST, EAST, EAST]
#: The walk to the cell due north of the thief, leaving step 6 free to wall it in (rule 46).
CORNER = [SOUTH, SOUTH, EAST, EAST, EAST]
WALL_IN = {6: (3, 3)}


async def await_step(peer) -> Outcome | None:
    """Poll until the step we are OWED has been applied, or our own budget runs out.

    One deadline per expected message, and nothing that arrives can renew it: a redelivery
    proves the opponent is alive but does not discharge what it owes us. A silent opponent is
    therefore classified by rule rather than crashing anybody.
    """
    peer.deadline.expect(f"turn {peer.inbox.next_step}", peer.budgets.turn_timeout)
    while True:
        raw = peer.transport.poll_turn()
        applied = peer.receive(raw) if raw is not None else []
        if applied:
            verdict = None
            for message in applied:
                verdict = verdict or peer.adjudicate(message, peer.answer(message))
            await peer.decode_last_hint()
            peer.deadline.clear()
            return verdict
        if peer.deadline.expired():
            return Outcome.TIMEOUT
        peer.clock.sleep(peer.budgets.poll_interval)


async def deliver_final(settler, waiter) -> None:
    """The settled seat delivers what it still owes; the other reads it and settles too."""
    final = await settler.terminal_message()
    if final is None:
        return
    await settler.transport.send_turn(final.to_wire())
    for message in waiter.receive(waiter.transport.poll_turn()):
        waiter.adjudicate(message, waiter.answer(message))


async def play(thief, police) -> Outcome:
    """The kit's step loop: thief, then police, until one of them can adjudicate."""
    for _ in range(TERMS.max_steps):
        for mover, other in ((thief, police), (police, thief)):
            await mover.transport.send_turn((await mover.take_turn()).to_wire())
            verdict = await await_step(other)
            if verdict is not None:
                await deliver_final(other, mover)
                return verdict
    return Outcome.SURVIVAL


async def game(monkeypatch, **kwargs):
    """One whole sub-game, then the reveal half of the audit exchange in both directions."""
    thief, police = peer_pair(monkeypatch, **kwargs)
    thief.seal_step_zero()
    police.seal_step_zero()
    outcome = await play(thief, police)
    await thief.send_audit(outcome.value)
    await police.send_audit(outcome.value)
    return thief, police, outcome


async def test_a_capture_answered_at_the_cell_the_cop_claimed(monkeypatch) -> None:
    thief, police, outcome = await game(monkeypatch, moves=CHASE)
    assert outcome is Outcome.CAPTURE and thief.outcome is Outcome.CAPTURE
    assert police.settled.answered_at == [3, 3] and police.settled.conceded is None
    assert thief.records[-1]["payload"]["verdict"] == "settled"
    assert thief.verify_audit_if_ready().passed
    assert police.verify_audit_if_ready().passed


async def test_a_rule_46_concession_rides_the_terminal_message(monkeypatch) -> None:
    """An ending only the thief can see. Silent, the cop waits out its budget and settles a
    sub-game it actually won as a timeout nobody caused."""
    thief, police, outcome = await game(monkeypatch, moves=CORNER, barriers=WALL_IN)
    assert outcome is Outcome.CAPTURE
    assert police.settled.conceded == {"claim": [3, 3], "caught": True}
    assert police.settled.answered_at is None
    assert thief.records[-1]["payload"]["move"] == "STAY"
    assert thief.verify_audit_if_ready().passed
    assert police.verify_audit_if_ready().passed


async def test_survival_is_claimed_at_the_threshold_never_inferred(monkeypatch) -> None:
    thief, police, outcome = await game(monkeypatch)
    assert outcome is Outcome.SURVIVAL and police.outcome is Outcome.SURVIVAL
    assert thief.step == TERMS.survival_threshold and thief.engine.survived()
    assert thief.verify_audit_if_ready().passed
    assert police.verify_audit_if_ready().passed


async def test_a_mutated_record_fails_the_opponents_audit(monkeypatch) -> None:
    """The iron rule: the opponent re-hashes every revealed record with its own serializer."""
    _, police, _ = await game(monkeypatch, moves=CHASE)
    reveal = police.transport.audits[0]
    reveal["records"] = [dict(record) for record in reveal["records"]]
    reveal["records"][3]["nonce"] = "0" * 32
    result = police.verify_audit_if_ready()
    assert not result.passed and result.tampered_steps == [3]
    assert "divergent_forms" in result.detail


async def test_a_silent_opponent_is_classified_by_our_own_budget(monkeypatch) -> None:
    """Never a self-terminate and never a crash: the deadline expires and rule 35 decides."""
    thief, police = peer_pair(monkeypatch)
    await thief.take_turn()
    assert await await_step(police) is Outcome.TIMEOUT
    assert police.clock.now() >= police.budgets.turn_timeout
