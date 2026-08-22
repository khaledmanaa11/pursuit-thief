"""Clocks, the pinned deadline rule, and the guarantee that a flood cannot renew a deadline.

The three `deadline_rule` rows are transcribed from the league kit's
`vectors/delivery_contract.json` (third-party reference material) and cross-checked against
the copied JSON. The row that matters is the third: the deadline expires on a lap where a
message DID arrive, because a receiver that checks its clock only on an empty poll never
checks it under a flood.

`Budgets` has its own file (`test_budgets.py`), matching the 150-line split in the source.
"""

from __future__ import annotations

import datetime
import json
import pathlib

import pytest

from pursuit.kit.deadlines import (
    DeadlineState,
    DeadlineTracker,
    FakeClock,
    MonotonicClock,
    deadline_decision,
    poll_until,
)
from pursuit.kit.inbox import Inbox

VECTOR_PATH = pathlib.Path(__file__).parent / "vectors" / "delivery_contract.json"

DEADLINE_ROWS = [
    (100.0, 90.0, False, False, "waiting"),
    (100.0, 90.0, True, True, "waiting"),
    (100.0, 100.0, True, True, "expired"),
]


@pytest.mark.parametrize(("deadline_at", "now", "arrived", "tolerated", "expected"),
                         DEADLINE_ROWS)
def test_every_published_deadline_row(deadline_at, now, arrived, tolerated, expected) -> None:
    assert deadline_decision(deadline_at, now, arrived, tolerated) == expected


def test_deadline_rows_match_the_copied_vector() -> None:
    if not VECTOR_PATH.exists():
        pytest.fail(f"the published vector has not been copied to {VECTOR_PATH}")
    rows = json.loads(VECTOR_PATH.read_text(encoding="utf-8"))["deadline_rule"]
    transcribed = [(r["deadline_at"], r["now"], r["arrived"], r["tolerated"], r["decision"])
                   for r in rows]
    assert transcribed == DEADLINE_ROWS


def test_deadline_expires_at_the_instant_not_after() -> None:
    """`>=`, not `>`: one microsecond of slack is one microsecond of unearned budget."""
    assert deadline_decision(5.0, 4.999) is DeadlineState.WAITING
    assert deadline_decision(5.0, 5.0) is DeadlineState.EXPIRED


def test_monotonic_clock_moves_forward_and_stamps_utc() -> None:
    clock = MonotonicClock()
    first = clock.now()
    clock.sleep(0.0)
    assert clock.now() >= first
    stamped = datetime.datetime.fromisoformat(clock.stamp())
    assert stamped.tzinfo is not None
    assert stamped.utcoffset() == datetime.timedelta(0)


def test_fake_clock_only_moves_when_told() -> None:
    clock = FakeClock(start=10.0)
    assert clock.now() == 10.0
    assert clock.advance(5.0) == 15.0
    clock.sleep(0.5)
    assert clock.now() == 15.5
    assert clock.stamp().startswith("1970-01-01T00:00:15")


def test_poll_until_returns_the_first_non_none() -> None:
    clock = FakeClock()
    answers = [None, None, "turn-3"]
    got = poll_until(lambda: answers.pop(0), budget=10.0, interval=1.0, clock=clock)
    assert got == "turn-3"
    assert clock.now() == 2.0


def test_poll_until_gives_up_on_its_own_budget() -> None:
    """Empty-handed is not an exception: a silent opponent is classified, never crashed on."""
    clock = FakeClock()
    got = poll_until(lambda: None, budget=3.0, interval=1.0, clock=clock)
    assert got is None
    assert clock.now() >= 3.0


def test_tracker_arms_reports_and_clears() -> None:
    clock = FakeClock()
    tracker = DeadlineTracker(clock)
    tracker.expect("turn 3", 10.0)
    assert tracker.label == "turn 3"
    assert tracker.expired() is False
    assert tracker.remaining() == 10.0
    clock.advance(10.0)
    assert tracker.expired() is True
    tracker.clear()
    assert tracker.label is None
    assert tracker.expired() is False


def test_an_unarmed_tracker_never_expires() -> None:
    tracker = DeadlineTracker(FakeClock(start=1_000.0))
    assert tracker.expired() is False
    assert tracker.remaining() == float("inf")


def test_remaining_never_goes_negative() -> None:
    clock = FakeClock()
    tracker = DeadlineTracker(clock)
    tracker.expect("audit", 2.0)
    clock.advance(9.0)
    assert tracker.remaining() == 0.0


def test_there_is_no_renew() -> None:
    """Absent by construction -- a tracker that can be renewed will be, under a flood."""
    assert not hasattr(DeadlineTracker(FakeClock()), "renew")


def test_a_flood_of_tolerated_traffic_cannot_renew_the_deadline() -> None:
    """40 redeliveries of a played step, and our own budget still runs out on schedule."""
    clock = FakeClock()
    tracker = DeadlineTracker(clock)
    inbox = Inbox(window=4, next_step=3, played={1: "c1", 2: "c2"})
    tracker.expect("turn 3", 10.0)
    for _ in range(40):
        assert inbox.offer({"step": 2, "commit": "c2"}) == []
        clock.advance(0.5)
    assert inbox.absorbed == 40
    assert tracker.label == "turn 3"
    assert tracker.expired() is True
    assert tracker.remaining() == 0.0


def test_the_inbox_holds_no_reference_to_a_tracker() -> None:
    """Structurally impossible to renew from the receiver, not merely discouraged."""
    inbox = Inbox(window=4)
    assert not any(isinstance(v, DeadlineTracker) for v in vars(inbox).values())
    assert not hasattr(inbox, "deadline")
