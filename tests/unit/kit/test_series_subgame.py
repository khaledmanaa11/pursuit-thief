"""`kit/series_subgame.py` -- the step loop, the deadline, and the reveal.

The peers here are `turn_fakes`' loopback pair, so the cop's walk is scripted and the ending
under test is the one named. What is asserted is the LOOP: that the thief moves first, that a
silent opponent is classified on our own budget rather than crashing anybody, that a settled
seat delivers what it still owes, and that an unreadable reveal is recorded rather than raised.
"""

from __future__ import annotations

import asyncio

from pursuit.kit.messages import AuditPayload
from pursuit.kit.outcome import Outcome, Role
from pursuit.kit.series_subgame import Reveal, await_applied, await_reveal, play_sub_game
from tests.unit.kit.turn_fakes import BUDGETS, peer_pair

SOUTH, EAST = "MOVE:S", "MOVE:E"
CHASE = [SOUTH, SOUTH, SOUTH, EAST, EAST, EAST]


class Ticker:
    """`turn_fakes`' peers share one `FakeClock`; this adds the async `rest` the loop takes."""

    def __init__(self, clock) -> None:
        self.clock = clock

    def now(self) -> float:
        return self.clock.now()

    async def rest(self, seconds: float) -> None:
        self.clock.sleep(seconds)
        await asyncio.sleep(0)


async def play_both(monkeypatch, **kwargs) -> tuple:
    """Run both seats of one sub-game concurrently on the in-memory transport pair."""
    thief, police = peer_pair(monkeypatch, **kwargs)
    thief.seal_step_zero()
    police.seal_step_zero()
    tick = Ticker(thief.clock)
    outcomes = await asyncio.gather(
        play_sub_game(thief, budgets=BUDGETS, clock=tick, log=lambda line: None),
        play_sub_game(police, budgets=BUDGETS, clock=tick, log=lambda line: None))
    return thief, police, outcomes


async def test_a_scripted_chase_ends_in_capture_on_both_sides(monkeypatch):
    thief, police, outcomes = await play_both(monkeypatch, moves=CHASE)
    assert outcomes == [Outcome.CAPTURE, Outcome.CAPTURE]
    assert police.settled.answered_at == [3, 3], "the cop settles on what the thief SAID"
    assert thief.records[-1]["payload"]["verdict"] == "settled"


async def test_the_thief_claims_survival_at_the_threshold(monkeypatch):
    thief, _police, outcomes = await play_both(monkeypatch)
    assert outcomes == [Outcome.SURVIVAL, Outcome.SURVIVAL]
    assert thief.step == thief.terms.survival_threshold


async def test_a_silent_opponent_is_classified_on_our_own_budget(monkeypatch):
    """Never a self-terminate and never a crash: the deadline expires and rule 35 decides."""
    thief, police = peer_pair(monkeypatch)
    tick = Ticker(thief.clock)
    verdict = await play_sub_game(police, budgets=BUDGETS, clock=tick, log=lambda line: None)
    assert verdict is Outcome.TIMEOUT
    assert police.clock.now() >= BUDGETS.turn_timeout
    assert thief.role is Role.THIEF


async def test_a_turn_order_disagreement_is_named_in_the_console(monkeypatch):
    _thief, police = peer_pair(monkeypatch)
    lines: list[str] = []
    await play_sub_game(police, budgets=BUDGETS, clock=Ticker(police.clock), log=lines.append)
    assert any("TURN-ORDER disagreement" in line for line in lines)


async def test_await_applied_gives_up_only_after_the_whole_turn_budget(monkeypatch):
    _thief, police = peer_pair(monkeypatch)
    assert await await_applied(police, budgets=BUDGETS, clock=Ticker(police.clock)) is None
    assert police.deadline.label is not None, "the deadline stays armed on an expiry"


async def test_await_reveal_audits_the_chain_and_keeps_it_for_the_log(monkeypatch):
    thief, police, _ = await play_both(monkeypatch, moves=CHASE)
    await thief.send_audit(Outcome.CAPTURE.value)
    reveal = await await_reveal(police, budgets=BUDGETS, clock=Ticker(police.clock))
    assert reveal.present and reveal.passed
    assert len(reveal.records) == len(thief.records), "a log carries BOTH sealed chains"


async def test_await_reveal_gives_up_when_no_reveal_arrives(monkeypatch):
    _thief, police = peer_pair(monkeypatch)
    reveal = await await_reveal(police, budgets=BUDGETS, clock=Ticker(police.clock))
    assert not reveal.present and not reveal.passed and reveal.records == []


async def test_an_unreadable_reveal_is_recorded_rather_than_raised(monkeypatch):
    """The error case: a malformed disclosure is the opponent's failure, not our crash."""
    _thief, police = peer_pair(monkeypatch)
    lines: list[str] = []
    police.transport.audits.append({"sender": "thief", "records": "not a list"})
    reveal = await await_reveal(police, budgets=BUDGETS, clock=Ticker(police.clock),
                                log=lines.append)
    assert not reveal.present and any("WireRefusal" in line for line in lines)


async def test_a_reveal_that_does_not_rehash_fails_our_audit(monkeypatch):
    thief, police, _ = await play_both(monkeypatch, moves=CHASE)
    records = [dict(record) for record in thief.records]
    records[3]["nonce"] = "0" * 32
    police.transport.audits.append(
        AuditPayload(sender="thief", records=records, result_claim="capture").to_wire())
    reveal = await await_reveal(police, budgets=BUDGETS, clock=Ticker(police.clock))
    assert reveal.present and not reveal.passed


def test_an_empty_reveal_is_neither_present_nor_passed():
    empty = Reveal()
    assert not empty.present and not empty.passed and empty.records == []
