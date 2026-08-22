"""The plumbing a live kit series runs on: a clock that yields, and one transport.

Split from `series.py` at the Segal Table 5 150-code-line ceiling. Everything here is
mechanical -- no schedule, no rules, no artifacts -- which is what makes the two failures it
prevents checkable on their own.

A WAIT THAT BLOCKS THE EVENT LOOP IS A WAIT THAT NEVER ENDS. Our FastMCP server and our
series driver share one loop: the inbound tool call that would satisfy the wait can only be
handled by that loop, so `time.sleep` inside a poll cadence stops the very delivery it is
waiting for. `MonotonicClock.sleep` does exactly that, correctly, for the synchronous kit
code it was written for -- so :class:`LoopClock` keeps `now()`/`stamp()` (the sealed record
and the deadline tracker read those) and adds :meth:`LoopClock.rest`, the only wait this
package's async loops ever take. A test hands in a clock whose `rest` advances a fake instead.

A POLL MUST NEVER BLOCK EITHER. `Inboxes` holds `asyncio.Queue`s and `await queue.get()` would
park us until something arrives -- past our own deadline, with no lap left to notice. Every
read here is `get_nowait`, so "nothing yet" is a value and the deadline is judged on every lap
(kit `deadlines.py`: the contract is that a flood cannot hold us past our own budget).
"""

from __future__ import annotations

import asyncio

from pursuit.kit.client import KitPeerClient
from pursuit.kit.deadlines import MonotonicClock
from pursuit.kit.tools import Inboxes


class LoopClock(MonotonicClock):
    """The live clock, with a wait that yields to the event loop instead of blocking it."""

    async def rest(self, seconds: float) -> None:
        """Give the loop *seconds* to deliver what we are waiting for."""
        await asyncio.sleep(seconds)


def take_queued(queue: asyncio.Queue) -> dict | None:
    """The next queued message, or None when nothing has arrived yet.

    Never awaits: an empty inbox is an answer, and a poll that parked on the queue would
    outlive the deadline that is supposed to classify a silent opponent.
    """
    try:
        return queue.get_nowait()
    except asyncio.QueueEmpty:
        return None


def drain_queue(queue: asyncio.Queue) -> int:
    """Discard everything queued; return how many messages were dropped.

    A SETTLED SEAT STOPS ACCEPTING. Between sub-games the opponent's next peer greets and
    pushes at us; anything still sitting in the turn queue belongs to the sub-game that just
    ended, and applying it to the next one is a step-numbering desync neither side can
    diagnose from its own artifacts (kit WARNINGS section 5).
    """
    dropped = 0
    while True:
        if take_queued(queue) is None:
            return dropped
        dropped += 1


class SeriesTransport:
    """The `turn.Transport` a live sub-game plays through: push out, poll our own inboxes.

    Outbound goes straight to the opponent's URL through `KitPeerClient` (retry ladder,
    at-least-once); inbound is whatever our own server's handlers enqueued. The two halves
    are deliberately not symmetric -- MCP pushes one way per session, so a peer that only
    serves answers tools and plays nothing.
    """

    def __init__(self, client: KitPeerClient, inboxes: Inboxes) -> None:
        self.client = client
        self.inboxes = inboxes

    async def send_turn(self, message: dict) -> None:
        """Push one half-turn to the opponent's `receive_turn`."""
        await self.client.send_turn(message)

    async def send_audit(self, payload: dict) -> None:
        """Push our end-of-sub-game reveal to the opponent's `submit_audit`."""
        await self.client.send_audit(payload)

    def poll_turn(self) -> dict | None:
        """The next inbound half-turn, or None."""
        return take_queued(self.inboxes.turns)

    def poll_audit(self) -> dict | None:
        """The opponent's reveal, or None while it has not arrived."""
        return take_queued(self.inboxes.audits)
