"""Layer 4: the ``caught: true`` that settled the game, checked against the evidence.

A capture pays 5 to the thief and 20 to the cop. Two shapes reach that settlement and they
audit differently (fact sheet D §3.5-§3.6):

* a **concession** -- a ``caught: true`` naming a cell we never claimed -- is a rule-46/47
  ending only the thief can see. It replaces a zeroed row, so it is worth +5 to the thief alone,
  and it is checked against OUR OWN barrier record: the cell must be on one of our barriers or
  boxed in by them, and the trail the thief itself revealed must end there;
* an **answer** -- a ``caught: true`` echoing the cell the cop claimed -- has no barrier half;
  it is the co-location shape. It is checked only for the trail, and that check is the one that
  matters most: a false answer pays the thief 5 AND the cop 20, so BOTH peers profit from the
  lie and neither can be left to catch it. That is why it is structural and not a matter of
  either side's good faith.

Both halves obey the same degradation contract as the physics layer: a reveal carrying no
positions is a legal schema (one real league team seals action and state only), so the
un-checkable half becomes a note, never an accusation.

Sanction is a choice, not a law (SPEC §3.1). This module reports; it never rewrites a result.
"""

from __future__ import annotations

from collections.abc import Iterable

from pursuit.kit.audit_physics import Scan, cell_of
from pursuit.kit.board import Board

NO_POSITIONS_CONCESSION = ("note: the reveal carries no positions, so the concession's trail "
                           "half could not be checked -- its schema, not an offence; the "
                           "barrier half is what the evidence supports")
NO_POSITIONS_ANSWER = ("note: the reveal carries no positions, so the answered capture's "
                       "co-location could not be re-checked -- its schema, not an offence")


def _own_barriers(cells: Iterable | None) -> set[tuple[int, int]]:
    """OUR barrier record as a cell set. Never the barrier list the thief reports about itself."""
    parsed = (cell_of(cell) for cell in (cells or ()))
    return {cell for cell in parsed if cell is not None}


def check_concession(scan: Scan, concession: object, *, board_size: int,
                     own_barriers: Iterable | None = None) -> None:
    """Corroborate a rule-46/47 concession against our barriers and their revealed trail.

    A concession the evidence does not support settles like a false survival claim -- it is
    five points over the zeroed row it replaced. Failure is recorded against the last revealed
    step; the caller decides the sanction.
    """
    claim = concession.get("claim") if isinstance(concession, dict) else concession
    cell = cell_of(claim)
    barriers = _own_barriers(own_barriers)
    problems: list[str] = []
    if cell is None:
        problems.append(f"the conceded claim {claim!r} is not a cell")
    elif not (cell in barriers or Board(board_size).boxed_in(cell, barriers)):
        problems.append(f"{list(cell)} is neither on one of our barriers nor boxed in by them "
                        f"(ours: {sorted(barriers)})")
    if scan.prev_pos is not None and cell is not None and scan.prev_pos != cell:
        problems.append(f"the revealed trail ends at {list(scan.prev_pos)}, not {list(cell)}")
    elif scan.prev_pos is None:
        scan.notes.append(NO_POSITIONS_CONCESSION)
    if problems:
        step = scan.final_step
        scan.failed.append(step)
        scan.notes.append(f"step {step} CONCESSION: the game settled on caught=true naming "
                          f"{claim!r}, but " + "; ".join(problems) + " -- a concession is worth "
                          "five points over the zeroed row it replaces, and one the evidence "
                          "does not support settles like a false survival claim")


def check_answer(scan: Scan, answered_at: object) -> None:
    """Re-check the co-location of a capture the thief ANSWERED at the cell we claimed.

    The only half there is: an answer carries no barrier story. If their revealed trail ends
    somewhere else, the capture both sides were paid for never happened.
    """
    cell = cell_of(answered_at)
    if scan.prev_pos is None:
        scan.notes.append(NO_POSITIONS_ANSWER)
        return
    if cell is not None and scan.prev_pos != cell:
        step = scan.final_step
        scan.failed.append(step)
        scan.notes.append(f"step {step} ANSWER: the game settled on caught=true at our claimed "
                          f"cell {list(cell)}, but the revealed trail ends at "
                          f"{list(scan.prev_pos)} -- a capture the thief's own reveal says never "
                          f"happened pays both sides, which is exactly why it is checked "
                          f"structurally and not left to either of them")
