"""Ordered delivery over an unordered, duplicating transport (SPEC 7.1, PROMOTED).

WHY THIS EXISTS AT ALL. Both registered wire shapes ride HTTP, which is at-least-once. A push
that is delivered but whose acknowledgement is lost is retried by a CORRECT client, so the
same message arrives twice by design -- not only on a bad tunnel. Of the three things a
receiver can do with the second copy, two are expensive: refusing it turns a flaky tunnel into
a technical loss (and the missing or contradictory report that follows zeroes BOTH teams under
rule 35), while applying it again updates belief, scent field and history twice from one real
move with NO error raised, surfacing later as a physics disagreement between two honest peers.
Only absorbing it leaves the state identical to a single delivery.

THE DEDUPE KEY IS THE COMMIT, NEVER `(kind, step)`. The commit is the one field a redelivery
cannot vary. Keying on it collapses a retry while keeping a SECOND, DIFFERENT commit for an
already-played step distinguishable -- and that case is tampering evidence, so it stays loud.
A `(kind, step)` key collapses both, silently. Transport tolerance, no rules tolerance:
`Equivocation` still collapses the game.

`delivery_decision` is a verbatim port of `verify_vectors.py::ref_delivery_decision` and is
checked row-for-row against `vectors/delivery_contract.json`. This class is only the state
that decision reads -- the split is deliberate, so a disagreement with the published table
fails a fixture rather than a counted game.

WHAT IS DELIBERATELY ABSENT: any reference to a `DeadlineTracker`. Tolerated traffic must
never renew a turn deadline, and the cleanest way to guarantee that is to make it
structurally impossible to try.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

#: Steps are a round counter numbered per peer, 1..max_steps. Structural, not a game value.
FIRST_STEP = 1


class Decision(str, Enum):
    """The six answers the pinned decision table may give."""

    APPLY = "apply"
    ABSORB = "absorb"
    DISCARD = "discard"
    BUFFER = "buffer"
    EQUIVOCATION = "equivocation"
    VIOLATION = "violation"


class Equivocation(Exception):  # noqa: N818 -- name fixed by the KIT-CONTRACTS §3 INBOX contract
    """A second, DIFFERENT commit for a step already played -- tampering evidence."""


class ProtocolViolation(Exception):  # noqa: N818 -- name fixed by the KIT-CONTRACTS §3 INBOX contract
    """An arrival past the reorder window, or one that is not a turn message at all."""


def delivery_decision(state: dict, arrival: dict) -> Decision:
    """What a receiver must do with an inbound turn message.

    `state`   = {"played": {step: commit}, "window": int, "next": step}
    `arrival` = {"step": int, "commit": str}

    The ordering is load-bearing: played-check FIRST (so a redelivery of a played step is
    absorbed even when it sits below `next`), then apply, then discard, then buffer, then
    violation. `played` is read by both str and int key because JSON round-trips integer keys
    to strings.
    """
    played, step, commit = state["played"], arrival["step"], arrival["commit"]
    if str(step) in played or step in played:
        seen = played.get(str(step), played.get(step))
        return Decision.ABSORB if seen == commit else Decision.EQUIVOCATION
    if step == state["next"]:
        return Decision.APPLY
    if step < state["next"]:
        # Below `next` and never played: `next` only advances past ACCEPTED steps, so this can
        # never become applicable. Buffering it would hold it forever and two conformant
        # receivers could legitimately diverge on it.
        return Decision.DISCARD
    if step - state["next"] <= state["window"]:
        return Decision.BUFFER
    return Decision.VIOLATION


def _arrival_of(message: object) -> dict:
    """Reduce an inbound frame to the two fields the decision reads, or refuse it.

    A frame with no step or no commit is not a late message and not a duplicate; there is
    nothing to dedupe on and nothing to order it by, so it is refused rather than guessed at.
    """
    if not isinstance(message, dict):
        raise ProtocolViolation(
            f"an inbound turn message must be a JSON object, got {type(message).__name__}")
    for key in ("step", "commit"):
        if key not in message:
            raise ProtocolViolation(f"inbound turn message has no '{key}' field: {message!r}")
    try:
        step = int(message["step"])
    except (TypeError, ValueError) as exc:
        raise ProtocolViolation(
            f"inbound turn message field 'step' must be an integer, got "
            f"{message['step']!r}") from exc
    commit = message["commit"]
    if not isinstance(commit, str) or not commit:
        raise ProtocolViolation(
            f"inbound turn message field 'commit' must be a non-empty string, got {commit!r}")
    return {"step": step, "commit": commit}


@dataclass
class Inbox:
    """Ordered delivery over an unordered, duplicating transport."""

    window: int
    next_step: int = FIRST_STEP
    played: dict[int, str] = field(default_factory=dict)
    buffered: dict[int, dict] = field(default_factory=dict)
    absorbed: int = 0

    def _state(self) -> dict:
        return {"played": {str(k): v for k, v in self.played.items()},
                "window": self.window, "next": self.next_step}

    def offer(self, message: dict) -> list[dict]:
        """Take one inbound message; return what is now ready to apply, in step order.

        An empty list means "nothing to do yet" -- the message was a duplicate we absorbed, a
        stale index we discarded, or it is buffered ahead of a gap. It never means "something
        went wrong": that is an exception.
        """
        arrival = _arrival_of(message)
        decision = delivery_decision(self._state(), arrival)
        if decision in (Decision.ABSORB, Decision.DISCARD):
            # Tolerated traffic: applied nowhere, renews nothing, counted so a flood is visible.
            self.absorbed += 1
            return []
        if decision is Decision.EQUIVOCATION:
            raise Equivocation(
                f"step {arrival['step']} was already played under commit "
                f"{self.played[arrival['step']]}, and a DIFFERENT commit {arrival['commit']} "
                f"has now arrived for it. Two commitments for one step is tampering evidence, "
                f"not a redelivery.")
        if decision is Decision.VIOLATION:
            raise ProtocolViolation(
                f"step {arrival['step']} is more than {self.window} ahead of the next expected "
                f"step ({self.next_step}) -- past the reorder window.")
        if decision is Decision.BUFFER:
            self.buffered[arrival["step"]] = message
            return []
        ready = [message]
        self.played[arrival["step"]] = arrival["commit"]
        self.next_step = arrival["step"] + 1
        while self.next_step in self.buffered:
            nxt = self.buffered.pop(self.next_step)
            self.played[self.next_step] = nxt["commit"]
            ready.append(nxt)
            self.next_step += 1
        return ready
