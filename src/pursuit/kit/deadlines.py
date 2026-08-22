"""The only kit module allowed to know what time it is.

Two things depend on that concentration. A seeded replay stays reproducible, because no
wall-clock value can reach a sealed payload or a policy decision from anywhere else; and a
test can advance time by hand instead of sleeping, so a whole series runs in milliseconds.

THE DEADLINE CONTRACT IS A PINNED DECISION, NOT A JUDGEMENT CALL.
`vectors/delivery_contract.json` -> `deadline_rule` fixes it in three rows: tolerated traffic
never moves the deadline, and the deadline is judged on laps where a message DID arrive.
`deadline_decision` is the verbatim port of `verify_vectors.py::ref_deadline_decision`, and
`DeadlineTracker` delegates to it rather than re-deciding, so a flood cannot renew a deadline
by construction. There is deliberately no `renew()`: a redelivered or early push proves the
opponent is alive but does not discharge what it owes us, so it must not buy the sender more
time. `Inbox` likewise holds no reference to a tracker -- making it structurally impossible
to try is cleaner than remembering not to.

`Budgets` and `BudgetError` live in `kit/budgets.py` (the 150-line split) and are re-exported
here so callers have ONE import path.
"""

from __future__ import annotations

import datetime
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from typing import Protocol

from pursuit.kit.budgets import KIT_BUDGETS_SOURCE, BudgetError, Budgets

__all__ = (
    "KIT_BUDGETS_SOURCE",
    "BudgetError",
    "Budgets",
    "Clock",
    "DeadlineState",
    "DeadlineTracker",
    "FakeClock",
    "MonotonicClock",
    "deadline_decision",
    "poll_until",
)


class DeadlineState(str, Enum):
    """The two answers `ref_deadline_decision` may give."""

    EXPIRED = "expired"
    WAITING = "waiting"


class Clock(Protocol):
    """The only interface any other kit module has to the passage of time."""

    def now(self) -> float:
        """Seconds from an arbitrary origin; only differences are meaningful."""

    def sleep(self, seconds: float) -> None:
        """Wait -- or, for a fake, advance -- by `seconds`."""

    def stamp(self) -> str:
        """An ISO-8601 UTC string for `TurnMessage.timestamp`."""


class MonotonicClock:
    """The live clock. Used by every process that talks to a real opponent."""

    def now(self) -> float:
        return time.monotonic()

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)

    def stamp(self) -> str:
        """Wire timestamp. It rides the message and never enters a sealed payload."""
        return datetime.datetime.now(datetime.timezone.utc).isoformat()


class FakeClock:
    """A clock that only moves when a test says so."""

    def __init__(self, start: float = 0.0) -> None:
        self._t = float(start)

    def now(self) -> float:
        return self._t

    def sleep(self, seconds: float) -> None:
        """Advance rather than block, so a polling loop is exercised instantly."""
        self._t += float(seconds)

    def advance(self, seconds: float) -> float:
        self._t += float(seconds)
        return self._t

    def stamp(self) -> str:
        """Deterministic and obviously synthetic: the fake epoch plus the fake seconds."""
        return datetime.datetime.fromtimestamp(self._t, tz=datetime.timezone.utc).isoformat()


def deadline_decision(
    deadline_at: float, now: float, arrived: bool = False, tolerated: bool = False
) -> DeadlineState:
    """Whether a deadline has expired -- evaluated on EVERY lap, not only on empty polls.

    `arrived` and `tolerated` are accepted and then deliberately discarded: neither can renew
    or defer the deadline, and that is the contract. Note `>=`: it expires AT `deadline_at`.
    """
    del arrived, tolerated
    return DeadlineState.EXPIRED if now >= deadline_at else DeadlineState.WAITING


def poll_until(
    predicate: Callable[[], object | None], budget: float, interval: float, clock: Clock
) -> object | None:
    """Call `predicate` until it returns something not-None, or OUR OWN budget runs out.

    Returning None is never a reason to self-terminate: a silent opponent is classified by
    rule, so the caller turns this into an outcome rather than an exception.
    """
    deadline = clock.now() + budget
    while clock.now() < deadline:
        got = predicate()
        if got is not None:
            return got
        clock.sleep(interval)
    return None


@dataclass
class DeadlineTracker:
    """One clock per EXPECTED message. No `renew()` exists, and that is load-bearing."""

    clock: Clock
    _deadline: float | None = field(default=None, init=False)
    _label: str | None = field(default=None, init=False)

    def expect(self, label: str, seconds: float) -> None:
        """Arm the deadline for the one message we are now owed."""
        self._label = label
        self._deadline = self.clock.now() + float(seconds)

    def clear(self) -> None:
        """Disarm -- called only when the AWAITED message was actually applied."""
        self._label = None
        self._deadline = None

    @property
    def label(self) -> str | None:
        """What we are waiting for, or None when nothing is armed."""
        return self._label

    def expired(self) -> bool:
        if self._deadline is None:
            return False
        return deadline_decision(self._deadline, self.clock.now()) is DeadlineState.EXPIRED

    def remaining(self) -> float:
        if self._deadline is None:
            return float("inf")
        return max(0.0, self._deadline - self.clock.now())
