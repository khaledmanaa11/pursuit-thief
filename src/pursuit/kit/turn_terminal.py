"""The last message a settled seat owes, and the audit exchange that closes the sub-game.

Split from `turn.py` at the Segal Table 5 150-code-line ceiling. :func:`final_message` and
:func:`verify_if_ready` take the peer itself because they read and write its own bookkeeping
(step counter, sealed chain, pending answer); the split here is mechanical, and the two pure
decisions -- what a concession is, and whether anything is still owed -- are separate
functions so each is checkable on an engine alone.

WITHOUT THE TERMINAL MESSAGE, A WON GAME SETTLES AS A TIMEOUT NOBODY CAUSED. A thief that sees
its own capture (rules 46/47) or that owes an answer returns immediately and delivers neither,
so the cop -- which cannot see the board -- waits out its budget and the two peers describe one
game two different ways. That contradiction is the shape App. E rule 35 zeroes, on BOTH teams.

The concession SUPERSEDES a stale pending answer: both are `caught: true` verdicts, but only
the concession is true of the position this final record seals, and it is the one the audit
corroborates against the cop's own barrier record.

The action is `STAY`, which is always legal, so the record chain stays physically consistent
and the opponent's audit still reproduces every commit. The scent field advances with it: the
terminal step is a real turn, and sending `{}` reads to a strict physics checker as a field
that vanished for one step (`{}` is the not-transmitted convention, not "done").
"""

from __future__ import annotations

from pursuit.kit.audit import AuditResult, audit_records
from pursuit.kit.board import STAY
from pursuit.kit.engine import SubGameEngine
from pursuit.kit.messages import TurnMessage, validate_audit
from pursuit.kit.records import COMMIT, SETTLED
from pursuit.kit.turn_transport import turn_message

#: The `intent` a terminal record seals. It states no claim at all, so it cannot be a bluff.
TRUTH = "truth"


def concession_for(engine: SubGameEngine) -> dict | None:
    """The rule-46/47 `caught: true` naming OUR OWN cell, or None when we are not captured.

    Returns None for the police seat by construction -- `self_captured` does, because both
    endings are facts about the thief's own position that no cop can observe.
    """
    if engine.self_captured() is None:
        return None
    return {"claim": [int(engine.position[0]), int(engine.position[1])], "caught": True}


def owes_final(engine: SubGameEngine, concession: dict | None,
               pending_answer: dict | None) -> bool:
    """True when a settled seat still owes the opponent one last sealed message."""
    return concession is not None or pending_answer is not None or engine.survived()


def final_message(peer) -> TurnMessage | None:
    """One last sealed record carrying whatever we still owe, or None when we owe nothing.

    Consumes `peer.pending_answer` exactly as `take_turn` does, so nothing can ride out twice.
    """
    concession = concession_for(peer.engine)
    if not owes_final(peer.engine, concession, peer.pending_answer):
        return None
    peer.step += 1
    peer.engine.step = peer.step
    record = peer.seal_action(STAY, TRUTH, "", SETTLED)
    message = turn_message(
        step=peer.step, role=peer.role, commit=record[COMMIT], hint="",
        smell_grid=peer.engine.trail.full_turn(peer.engine.position),
        timestamp=peer.clock.stamp(), answer=concession or peer.pending_answer,
        survived=peer.engine.survived())
    peer.pending_answer = None
    return message


def verify_reveal(raw: dict, engine: SubGameEngine, terms, *, played: dict,
                  concession: dict | None, answered_at: list | None) -> AuditResult:
    """Re-hash an opponent's revealed chain with OUR serializer, all four layers armed.

    `own_barriers` is our OWN board record, never the barrier list the thief reports about
    itself -- that is the whole point of corroborating a concession. Raises `WireRefusal`
    when the reveal is not an audit payload at all.
    """
    payload = validate_audit(raw)
    return audit_records(
        payload.records, played=played, board_size=terms.board_size,
        barriers_max=terms.barriers_max, max_steps=terms.max_steps,
        concession=concession, answered_at=answered_at,
        own_barriers=[list(cell) for cell in engine.barriers])


def verify_if_ready(peer) -> AuditResult | None:
    """The opponent's reveal audited, or None while it has not arrived.

    None is deliberately not `skipped()`: against a live peer the reveal arrives when it
    arrives, and recording a skipped audit the moment the inbox happens to be empty makes an
    honest opponent look silent.
    """
    theirs = peer.transport.poll_audit()
    if theirs is None:
        return None
    return verify_reveal(theirs, peer.engine, peer.terms, played=peer.inbox.played,
                         concession=peer.settled.conceded,
                         answered_at=peer.settled.answered_at)
