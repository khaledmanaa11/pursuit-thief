"""What ends a kit sub-game, and what this seat is entitled to say about it.

Split out of ``engine.py`` at the 150-line gate (CLAUDE.md Table 5: split, never compress).
These four are the *decisions* the half-engine makes about endings and disclosure, as opposed to
the bookkeeping of our own actions -- and they are pure functions of (board, role, position,
barriers), which makes each one checkable without standing a whole engine up.

The asymmetry they encode is the book's, not a convenience: rules 46 and 47 end the game at a
position only the THIEF can see, so :func:`self_captured` returns None for the police seat by
construction rather than by a caller remembering to ask only when it is the thief.
"""

from __future__ import annotations

from pursuit.kit.board import Board, Cell
from pursuit.kit.outcome import Outcome, Role


def capture_answer(role: Role | str, position: Cell, claim: Cell | None) -> dict | None:
    """The thief's obligatory honest answer to a capture claim (rules 21-22).

    Returns None when nothing is owed -- no claim arrived, or we are the police, who are never
    asked. Truth here is also the cheapest move available: our own sealed ``state`` string
    carries our position, so a denial is contradicted by our own revealed log at the audit.

    Raises
    ------
    ValueError
        If ``role`` is not a Role, or ``claim`` is not a two-element cell.
    """
    if claim is None or Role(role) is not Role.THIEF:
        return None
    cells = list(claim)
    if len(cells) != 2:
        raise ValueError(f"a capture claim is a [row, col] pair, got {cells!r}")
    cell = (int(cells[0]), int(cells[1]))
    return {"claim": [cell[0], cell[1]], "caught": cell == (position[0], position[1])}


def self_captured(
    board: Board, role: Role | str, position: Cell, barriers: set[Cell]
) -> Outcome | None:
    """Terminal conditions only the thief can see: walled in place, or trapped.

    Rule 46 is a barrier dropped on our own cell; rule 47 is having no legal move at all --
    every orthogonal neighbour a barrier or off the board, which is why a thief in a corner
    needs only two barriers. STAY does not rescue it: the rule is about movement.

    Raises
    ------
    ValueError
        If ``role`` is not a Role.
    """
    if Role(role) is not Role.THIEF:
        return None
    cell = (position[0], position[1])
    if cell in barriers:
        return Outcome.CAPTURE
    if board.boxed_in(cell, barriers):
        return Outcome.CAPTURE
    return None


def survived(role: Role | str, step: int, survival_threshold: int) -> bool:
    """True once the thief has reached the survival threshold. The comparison is ``>=``.

    Survival is *claimed*, never inferred: the cop cannot count our steps for us, so a thief
    that reaches the threshold and says nothing leaves the cop waiting for a turn that will
    never come.

    Raises
    ------
    ValueError
        If ``role`` is not a Role.
    """
    return Role(role) is Role.THIEF and step >= survival_threshold


def state_string(board: Board, position: Cell, barriers: set[Cell]) -> str:
    """The sealed ``state`` field -- OUR OWN position only, never the rival's.

    Spelling pinned by SPEC §3 to the reference's own, including the space after the comma that
    Python's list repr produces: ``grid=7x7;self=[2, 4];barriers=[[1, 1]]``. It carries no
    shared board frame because there is none -- each side seals what it alone knows.
    """
    walls = sorted(list(b) for b in barriers)
    return (f"grid={board.size}x{board.size};"
            f"self={[position[0], position[1]]};barriers={walls}")
