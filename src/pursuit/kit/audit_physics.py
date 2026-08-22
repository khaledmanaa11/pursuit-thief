"""Layers 1 and 3 of the mutual audit: integrity, and physics read off the position trail.

Ported from the kit's ``sparring/audit.py``. Two of its hard-won lessons are the reason this
file reads the way it does, and both were paid for in real league games:

* **A record's ``move`` spelling is NOT an interop constraint.** An earlier revision of the kit
  rejected any token outside its own ``MOVE:<D>`` vocabulary, and two real teams spell theirs
  ``"E"`` -- so it called an honest, sealed, counted series TAMPERED. The physics are therefore
  judged from the POSITION TRAIL. Where the token happens to be one we recognise it is
  cross-checked against the displacement the positions actually show, which is free and can
  never fire on a vocabulary we simply do not know.
* **A reveal that carries no positions at all is a legal schema**, not an offence. Such a record
  is skipped by the physics layer rather than failed, and the capture layer degrades to a note.

One deliberate hardening over the port: every value here is opponent-controlled, so a malformed
reveal must FAIL A RECORD, never raise out of the audit. ``canonical.commit`` raises TypeError
on a non-``str`` nonce (its own docstring says the verifier must treat that as a failed
verification) and ``int()`` raises on a junk ``step``; :func:`step_of` and :func:`recompute`
absorb both.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from pursuit.kit.board import MOVE_DELTA
from pursuit.kit.canonical import canonical_str, commit
from pursuit.kit.records import COMMIT, NONCE, PAYLOAD, PLACED_BARRIER

#: Enough hash notes to diagnose, not the whole log; the physics budget is the kit's own wider
#: one, because a fabricated log fails many steps and one line of it explains nothing.
MAX_HASH_NOTES = 3
MAX_PHYSICS_NOTES = 6

#: The step number stamped on a record whose payload does not carry a usable one, and the
#: cell an unreadable `position` is treated as -- off every board, so the bounds check fires.
NO_STEP = -1
NO_CELL = (-1, -1)


@dataclass
class Scan:
    """What one walk over a revealed chain learned. The audit layers mutate it in place."""

    failed: list[int] = field(default_factory=list)
    tampered: list[int] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    revealed_by_step: dict[int, dict] = field(default_factory=dict)
    prev_pos: tuple[int, int] | None = None
    barriers_seen: int = 0

    @property
    def final_step(self) -> int:
        """The last revealed game step -- what a settlement failure is reported against."""
        return max(self.revealed_by_step) if self.revealed_by_step else NO_STEP


def cell_of(claim: object) -> tuple[int, int] | None:
    """``(row, col)`` from anything the opponent may have put there, or None if it is not a cell."""
    try:
        return (int(claim[0]), int(claim[1]))  # type: ignore[index]
    except (TypeError, ValueError, IndexError, KeyError):
        return None


def step_of(payload: object) -> int:
    """The record's own step number, or :data:`NO_STEP` when it does not carry a usable one."""
    if not isinstance(payload, dict):
        return NO_STEP
    try:
        return int(payload.get("step", NO_STEP))
    except (TypeError, ValueError):
        return NO_STEP


def recompute(payload: object, nonce: object) -> str | None:
    """OUR commit for their ``(payload, nonce)``, or None when it cannot be computed at all."""
    try:
        return commit(payload, nonce)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _note_mismatch(scan: Scan, step: int, claimed: object, recomputed: str | None,
                   payload: object) -> None:
    """Record an integrity failure -- the one rule 20 calls tampering, kept apart from physics."""
    scan.failed.append(step)
    scan.tampered.append(step)
    if len(scan.notes) >= MAX_HASH_NOTES:
        return
    try:
        ours = canonical_str(payload)
    except (TypeError, ValueError) as exc:
        ours = f"<not serialisable: {exc}>"
    scan.notes.append(f"step {step}: they committed {claimed}, we recompute {recomputed}\n"
                      f"      our canonical form of their payload:\n      {ours}")


def check_physics(scan: Scan, payload: dict, step: int, board_size: int | None,
                  barriers_max: int | None, max_steps: int | None) -> None:
    """Judge one revealed game-turn record. Each optional bound that is given arms its check."""
    problems: list[str] = []
    pos, move = payload.get("position"), payload.get("move")
    cell = cell_of(pos)
    if cell is None:
        problems.append(f"position {pos!r} is not a cell")
        cell = NO_CELL
    row, col = cell
    if board_size is not None and not (0 <= row < board_size and 0 <= col < board_size):
        problems.append(f"position {list(cell)} is off the {board_size}x{board_size} board")
    prev = scan.prev_pos
    if prev is not None:
        if abs(row - prev[0]) + abs(col - prev[1]) > 1:
            problems.append(f"position jumps {list(prev)} -> {list(cell)}: more than one "
                            f"orthogonal step between consecutive revealed records")
        if move in MOVE_DELTA:
            want, got = MOVE_DELTA[move], (row - prev[0], col - prev[1])
            if got != want:
                problems.append(f"move {move!r} says {want} but the positions moved {got}")
    scan.prev_pos = cell
    if payload.get("verdict") == PLACED_BARRIER:
        scan.barriers_seen += 1
        if barriers_max is not None and scan.barriers_seen > barriers_max:
            problems.append(f"barrier placement #{scan.barriers_seen} exceeds the signed quota "
                            f"of {barriers_max}")
    if max_steps is not None and step > max_steps + 1:
        problems.append(f"step {step} is past the ceiling ({max_steps} + a terminal)")
    if problems:
        scan.failed.append(step)
        if len(scan.notes) < MAX_PHYSICS_NOTES:
            scan.notes.append(f"step {step} PHYSICS: " + "; ".join(problems))


def scan_records(records: list[dict], *, board_size: int | None = None,
                 barriers_max: int | None = None, max_steps: int | None = None) -> Scan:
    """Re-hash every revealed record and walk its position trail. Never raises on their data."""
    scan = Scan()
    for record in records:
        if not isinstance(record, dict):
            scan.failed.append(NO_STEP)
            scan.notes.append(f"a revealed record is not an object: {type(record).__name__}")
            continue
        payload, nonce, claimed = record.get(PAYLOAD), record.get(NONCE), record.get(COMMIT)
        if payload is None or nonce is None or claimed is None:
            scan.failed.append(step_of(payload))
            scan.notes.append("a revealed record is missing payload, nonce or commit")
            continue
        step = step_of(payload)
        recomputed = recompute(payload, nonce)
        if recomputed != claimed:
            _note_mismatch(scan, step, claimed, recomputed, payload)
            continue
        if step >= 1:
            scan.revealed_by_step[step] = record
        if step < 1 or not isinstance(payload, dict) or "position" not in payload:
            continue
        check_physics(scan, payload, step, board_size, barriers_max, max_steps)
    return scan
