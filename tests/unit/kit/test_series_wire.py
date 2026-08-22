"""`kit/series_wire.py` -- the clock that yields, the polls that never block, one transport.

The two properties under test are the ones whose absence is invisible until a live run hangs:
a poll that returns None instead of parking on an empty queue, and a wait that gives the event
loop a chance to deliver what it is waiting for.
"""

from __future__ import annotations

import asyncio

import pytest

from pursuit.kit.series_wire import LoopClock, SeriesTransport, drain_queue, take_queued
from pursuit.kit.tools import Inboxes


class RecordingClient:
    """A `KitPeerClient` double that only remembers what it was asked to push."""

    def __init__(self, fail: bool = False) -> None:
        self.turns: list[dict] = []
        self.audits: list[dict] = []
        self.fail = fail

    async def send_turn(self, message: dict) -> dict:
        if self.fail:
            raise RuntimeError("no peer")
        self.turns.append(message)
        return {"ok": True}

    async def send_audit(self, payload: dict) -> dict:
        self.audits.append(payload)
        return {"ok": True}


async def test_take_queued_returns_the_next_message_then_none():
    queue: asyncio.Queue = asyncio.Queue()
    queue.put_nowait({"step": 1})
    assert take_queued(queue) == {"step": 1}
    assert take_queued(queue) is None, "an empty inbox is a value, never a park"


async def test_take_queued_never_awaits_on_an_empty_queue():
    """The error case that matters: an empty poll must finish, not hang out the deadline."""
    queue: asyncio.Queue = asyncio.Queue()
    assert await asyncio.wait_for(asyncio.to_thread(take_queued, queue), timeout=1) is None


async def test_drain_queue_reports_how_many_it_dropped():
    queue: asyncio.Queue = asyncio.Queue()
    for step in range(3):
        queue.put_nowait({"step": step})
    assert drain_queue(queue) == 3
    assert drain_queue(queue) == 0, "draining an empty queue drops nothing"


async def test_loop_clock_rests_without_blocking_the_loop():
    clock = LoopClock()
    ticked = []

    async def other() -> None:
        ticked.append(True)

    task = asyncio.ensure_future(other())
    await clock.rest(0.01)
    await task
    assert ticked == [True], "a blocking sleep would starve the very delivery we wait for"
    assert isinstance(clock.now(), float) and clock.stamp().endswith("+00:00")


async def test_transport_pushes_outbound_and_polls_our_own_inboxes():
    inboxes, client = Inboxes(), RecordingClient()
    transport = SeriesTransport(client, inboxes)
    await transport.send_turn({"step": 1})
    await transport.send_audit({"sender": "police", "records": [], "result_claim": "capture"})
    inboxes.turns.put_nowait({"step": 2})
    inboxes.audits.put_nowait({"sender": "thief"})
    assert client.turns == [{"step": 1}] and client.audits[0]["result_claim"] == "capture"
    assert transport.poll_turn() == {"step": 2}
    assert transport.poll_audit() == {"sender": "thief"}
    assert transport.poll_turn() is None and transport.poll_audit() is None


async def test_transport_lets_a_push_failure_reach_the_caller():
    """The error case: delivery failure is the caller's to classify, never swallowed here."""
    transport = SeriesTransport(RecordingClient(fail=True), Inboxes())
    with pytest.raises(RuntimeError):
        await transport.send_turn({"step": 1})
