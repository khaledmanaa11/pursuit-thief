"""The end-of-game mutual audit -- the iron rule (book ch.5, App. E rules 19-20).

Each side reveals every record with its nonce and the OPPONENT re-hashes them with its own
serializer. A mismatch is tampering by definition, with no room for interpretation and no
statistical margin, and the sanction is total whatever happened on the board.

Which is exactly why a serialization difference is so expensive: two HONEST peers whose JSON
differs by one escaped character each fail to reproduce the other's commits, each conclude the
other tampered, and both score zero. That is the failure ``pursuit.kit.canonical`` exists to
prevent, and it is why a hash mismatch here prints both canonical strings and points at the
kit's ``divergent_forms`` vector -- the most common cause is not tampering at all but building
the commit from a different one of the three published constructions.

Four layers, each armed by the optional arguments the caller passes (the kit's first revision
had only layer 1 and a wholly fabricated log -- a game never played, diagonal moves at off-board
coordinates -- passed it, because the only check was re-hashing each record against the commit
embedded in that same record):

1. **integrity**, always -- :func:`~pursuit.kit.audit_physics.scan_records`;
2. **binding** (``played``) -- the revealed game must be the game that arrived on the wire;
3. **physics** (``board_size`` / ``barriers_max`` / ``max_steps``) -- judged from the trail;
4. **the settling ``caught: true``** (``concession`` / ``answered_at`` / ``own_barriers``) --
   :mod:`pursuit.kit.audit_capture`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from pursuit.kit.audit_capture import check_answer, check_concession
from pursuit.kit.audit_physics import Scan, scan_records
from pursuit.kit.records import COMMIT

#: Printed under a HASH mismatch only. Under a physics or binding failure it would send an
#: honest team hunting a serialization bug it does not have -- which is how a spelling
#: complaint once read as tampering.
DIVERGENT_FORMS_ADVICE = (
    "\n    Before concluding tampering: the release publishes THREE different commit "
    "constructions, and building from the wrong one fails every audit in good faith. Hash one "
    "of their records under all three with the `divergent_forms` entry in "
    "vectors/commit_reveal.json -- if one of the others matches, that is the bug. Otherwise "
    "compare the canonical strings for an escaped non-ASCII character (SPEC section 2).")

NOTE_JOINER = "\n    "
NO_RECORDS_DETAIL = "no revealed records -- the game never reached settlement"


@dataclass
class AuditResult:
    """The verdict on one opponent's revealed chain."""

    passed: bool
    verified_steps: int
    failed_steps: list[int] = field(default_factory=list)
    detail: str = ""
    skipped: bool = False
    #: The steps whose commit did not reproduce -- the INTEGRITY failures, which are the ones
    #: rule 20 calls tampering. Kept apart from the physics and binding failures: a caller that
    #: reports "does not reproduce its commitment" over a physics complaint sends an honest
    #: team hunting a serialization bug it does not have.
    tampered_steps: list[int] = field(default_factory=list)

    def to_wire(self) -> dict:
        """The four fields the artifacts carry. ``detail`` and ``tampered_steps`` stay local:
        the first is a diagnostic for our own console, the second an accusation that belongs in
        a report a human reads, not in a field the accused re-serialises."""
        return {"passed": self.passed, "verified_steps": self.verified_steps,
                "failed_steps": list(self.failed_steps), "skipped": self.skipped}


def check_binding(scan: Scan, played: dict) -> None:
    """Layer 2: the revealed game must be the game we received.

    For every step up to the frontier we consumed, the revealed commit must EQUAL the one that
    arrived at the time, and every received step must be revealed. Steps PAST the frontier are
    tolerated -- a game legitimately ends before the receiver drains the sender's last messages.
    """
    steps = sorted(int(step) for step in played)
    frontier = max(steps)
    for step in steps:
        received = played.get(step, played.get(str(step)))
        revealed = scan.revealed_by_step.get(step)
        if revealed is None:
            scan.failed.append(step)
            scan.notes.append(f"step {step} BINDING: received in play (commit {received}) but "
                              f"missing from the reveal -- a withheld turn")
        elif revealed.get(COMMIT) != received:
            scan.failed.append(step)
            scan.notes.append(f"step {step} BINDING: revealed under commit "
                              f"{revealed.get(COMMIT)} but PLAYED under {received} -- the "
                              f"revealed log is a different game than the one on the wire")
    for step in sorted(scan.revealed_by_step):
        if step <= frontier and step not in played and str(step) not in played:
            scan.failed.append(step)
            scan.notes.append(f"step {step} BINDING: revealed, inside our consumed range, but "
                              f"never received in play")


def audit_records(records: list[dict], *, played: dict | None = None,
                  board_size: int | None = None, barriers_max: int | None = None,
                  max_steps: int | None = None, concession: dict | None = None,
                  answered_at: list | None = None,
                  own_barriers: list | None = None) -> AuditResult:
    """Re-hash every revealed record with OUR serializer -- and close the commit-reveal loop.

    See the module docstring for the four layers. Passing only *records* runs layer 1 alone,
    which is exactly the hollow check that let a fabricated log through: arm what you can.
    """
    scan = scan_records(records, board_size=board_size, barriers_max=barriers_max,
                        max_steps=max_steps)
    if played:
        check_binding(scan, played)
    if concession is not None and board_size is not None:
        check_concession(scan, concession, board_size=board_size, own_barriers=own_barriers)
    if answered_at is not None:
        check_answer(scan, answered_at)
    failed = sorted(set(scan.failed))
    result = AuditResult(passed=not failed, verified_steps=max(0, len(records) - len(failed)),
                         failed_steps=failed, tampered_steps=sorted(set(scan.tampered)))
    if failed:
        result.detail = NOTE_JOINER.join(scan.notes)
        if scan.tampered:
            result.detail += DIVERGENT_FORMS_ADVICE
    return result


def skipped() -> AuditResult:
    """No audit is possible when a game never produced revealed records.

    The reference skips the audit on timeout and stop, and so do we -- but it is recorded as
    skipped rather than passed. A hollow "verified" entry in an artifact is worse than an
    honest absence.
    """
    return AuditResult(passed=False, verified_steps=0, skipped=True, detail=NO_RECORDS_DETAIL)
