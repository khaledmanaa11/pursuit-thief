"""The at-least-once receiver contract, row for row.

The decision table below is transcribed from the league kit's
`vectors/delivery_contract.json` (SPEC 7.1, status PROMOTED) -- third-party reference
material, reproduced here as a fixture. It is held inline rather than only read from the
copied JSON so this suite can never pass by accident on a missing file; when the copy does
exist under `tests/unit/kit/vectors/`, `test_table_matches_the_copied_vector` asserts the two
agree, so a drifting transcription fails loudly instead of silently testing our own opinion.

The two rows that carry the whole point: a redelivery of a played step with the SAME commit is
absorbed, and a DIFFERENT commit for that same step is equivocation. A `(kind, step)` dedupe
key collapses both into the first, silently -- which is why the key is the commit.
"""

from __future__ import annotations

import json
import pathlib

import pytest

from pursuit.kit.inbox import (
    Decision,
    Equivocation,
    Inbox,
    ProtocolViolation,
    delivery_decision,
)

VECTOR_PATH = pathlib.Path(__file__).parent / "vectors" / "delivery_contract.json"

STATE = {"played": {"1": "c1", "2": "c2"}, "window": 2, "next": 3}
ROWS = [
    (3, "c3", "apply"),
    (2, "c2", "absorb"),
    (2, "cX", "equivocation"),
    (4, "c4", "buffer"),
    (5, "c5", "buffer"),
    (6, "c6", "violation"),
    (0, "c0", "discard"),
]
NO_WINDOW_STATE = {"played": {"1": "c1", "2": "c2"}, "window": 0, "next": 3}


def _played_inbox(window: int = 2) -> Inbox:
    """A receiver in exactly the fixture's state: steps 1 and 2 played, expecting 3."""
    return Inbox(window=window, next_step=3, played={1: "c1", 2: "c2"})


@pytest.mark.parametrize(("step", "commit", "expected"), ROWS)
def test_every_published_row(step: int, commit: str, expected: str) -> None:
    assert delivery_decision(STATE, {"step": step, "commit": commit}) == expected


def test_no_reorder_window_refuses_a_one_ahead_arrival() -> None:
    """window=0 turns an ordinary retry race into a violation -- the fixture's own warning."""
    got = delivery_decision(NO_WINDOW_STATE, {"step": 4, "commit": "c4"})
    assert got is Decision.VIOLATION


def test_table_matches_the_copied_vector() -> None:
    if not VECTOR_PATH.exists():
        pytest.fail(
            f"the published vector has not been copied to {VECTOR_PATH}; the inline table "
            f"cannot be cross-checked")
    vector = json.loads(VECTOR_PATH.read_text(encoding="utf-8"))
    assert vector["state"] == STATE
    transcribed = [(a["arrival"]["step"], a["arrival"]["commit"], a["decision"])
                   for a in vector["arrivals"]]
    assert transcribed == ROWS
    assert vector["no_reorder_window"]["state"] == NO_WINDOW_STATE
    assert vector["no_reorder_window"]["decision"] == "violation"


def test_apply_returns_the_message_and_advances() -> None:
    inbox = _played_inbox()
    message = {"step": 3, "commit": "c3", "hint": "anything"}
    assert inbox.offer(message) == [message]
    assert inbox.next_step == 4
    assert inbox.played[3] == "c3"
    assert inbox.absorbed == 0


def test_redelivery_is_absorbed_and_changes_nothing() -> None:
    inbox = _played_inbox()
    assert inbox.offer({"step": 2, "commit": "c2"}) == []
    assert inbox.absorbed == 1
    assert inbox.next_step == 3
    assert inbox.played == {1: "c1", 2: "c2"}


def test_a_different_commit_for_a_played_step_raises() -> None:
    inbox = _played_inbox()
    with pytest.raises(Equivocation, match="DIFFERENT commit"):
        inbox.offer({"step": 2, "commit": "cX"})


def test_buffered_arrivals_drain_in_step_order() -> None:
    """Two ahead-of-time arrivals, then the gap filler; all three come back in order."""
    inbox = _played_inbox()
    five = {"step": 5, "commit": "c5"}
    four = {"step": 4, "commit": "c4"}
    assert inbox.offer(five) == []
    assert inbox.offer(four) == []
    three = {"step": 3, "commit": "c3"}
    assert inbox.offer(three) == [three, four, five]
    assert inbox.next_step == 6
    assert inbox.buffered == {}


def test_past_the_window_raises_protocol_violation() -> None:
    inbox = _played_inbox()
    with pytest.raises(ProtocolViolation, match="past the reorder window"):
        inbox.offer({"step": 6, "commit": "c6"})


def test_a_stale_index_is_discarded_not_buffered() -> None:
    """Step 0 can never become applicable; buffering it would hold it forever."""
    inbox = _played_inbox()
    assert inbox.offer({"step": 0, "commit": "c0"}) == []
    assert inbox.buffered == {}
    assert inbox.absorbed == 1


def test_dedupe_is_on_the_commit_not_on_the_step() -> None:
    """The same step twice: identical commit absorbs, different commit stays loud."""
    inbox = Inbox(window=4)
    inbox.offer({"step": 1, "commit": "aa"})
    assert inbox.offer({"step": 1, "commit": "aa"}) == []
    with pytest.raises(Equivocation):
        inbox.offer({"step": 1, "commit": "bb"})


@pytest.mark.parametrize("message", [
    "not-a-dict",
    {"commit": "c3"},
    {"step": 3},
    {"step": "three", "commit": "c3"},
    {"step": 3, "commit": ""},
    {"step": 3, "commit": 17},
])
def test_a_malformed_frame_is_refused(message: object) -> None:
    """Nothing to dedupe on and nothing to order it by, so it is refused, never guessed at."""
    with pytest.raises(ProtocolViolation):
        _played_inbox().offer(message)
