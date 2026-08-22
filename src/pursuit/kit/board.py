"""Board geometry, move legality and barrier targets for the reference-v3 kit wire.

Port of the kit's ``sparring/rules/board.py`` (fact sheet D §1). A cell is ``(row, col)``,
row first, origin top-left, index base 0 -- so ``MOVE:N`` DECREASES the row and the row grows
southward. On the wire a cell is a two-element JSON array ``[r, c]``.

``IllegalMove`` is defined HERE rather than in ``engine.py`` (where the kit puts it) because
:meth:`Board.apply` raises it and the engine imports the board, not the other way round.
``pursuit.kit.engine`` re-exports this same class, so there is exactly one exception type and
``from pursuit.kit.engine import IllegalMove`` reads the way the kit's does.

No game numbers live here: board size, quota and ceilings are all passed in by the caller from
config. The direction deltas and the token spellings are structural wire names, not quantities.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

Cell = tuple[int, int]
Move = str

STAY = "STAY"

#: Wire spelling of each action -> its ``(dr, dc)`` displacement.
MOVE_DELTA: dict[Move, Cell] = {
    "MOVE:N": (-1, 0),
    "MOVE:S": (1, 0),
    "MOVE:W": (0, -1),
    "MOVE:E": (0, 1),
    STAY: (0, 0),
}

#: The four real moves, in the fixed order the kit returns them (seeded runs reproduce).
ORTHOGONAL: tuple[Move, ...] = ("MOVE:N", "MOVE:S", "MOVE:W", "MOVE:E")

#: Every legal action token, STAY last -- the order ``legal_moves`` preserves.
TOKENS: tuple[Move, ...] = (*ORTHOGONAL, STAY)


class IllegalMove(Exception):  # noqa: N818 -- name fixed by the KIT-CONTRACTS §3 RULES contract
    """Raised when an action -- ours or the opponent's declared one -- the physics forbid.

    Rejecting it is the enforcement the book asks for (App. E rules 13-14): each side polices
    the other's physics, because under hidden positions there is nobody else to do it.
    """


@dataclass(frozen=True)
class Board:
    """A square grid with the origin at the top-left and axes starting at 0.

    Raises
    ------
    TypeError
        If ``size`` is not an int.
    ValueError
        If ``size`` is not positive (a board with no cells has no physics).
    """

    size: int

    def __post_init__(self) -> None:
        if isinstance(self.size, bool) or not isinstance(self.size, int):
            raise TypeError(f"board size must be int, got {type(self.size).__name__!r}")
        if self.size < 1:
            raise ValueError(f"board size must be positive, got {self.size}")

    def in_bounds(self, cell: Cell) -> bool:
        """True when ``cell`` is on the grid."""
        r, c = cell
        return 0 <= r < self.size and 0 <= c < self.size

    def apply(self, cell: Cell, token: Move) -> Cell:
        """The cell ``token`` displaces ``cell`` to. Pure geometry -- bounds and barriers are
        :meth:`legal_moves`' business, not this one's.

        Raises
        ------
        IllegalMove
            If ``token`` is not one of the five wire tokens. No diagonals exist to name.
        """
        if token not in MOVE_DELTA:
            raise IllegalMove(f"unknown move token {token!r}; legal tokens: {list(TOKENS)}")
        dr, dc = MOVE_DELTA[token]
        return (cell[0] + dr, cell[1] + dc)

    def neighbours(self, cell: Cell) -> list[Cell]:
        """The orthogonally adjacent cells that exist on the board. Never diagonals.

        Off-board neighbours are simply absent, which is why a corner thief needs only two
        barriers to be boxed in (rule 47).
        """
        return [self.apply(cell, m) for m in ORTHOGONAL if self.in_bounds(self.apply(cell, m))]

    def legal_moves(self, cell: Cell, barriers: Iterable[Cell]) -> list[Move]:
        """Every action legal from ``cell``, in a fixed order, STAY always last.

        STAY is always legal, for both roles: it is how a cop spends the turn it places a
        barrier, and a legal thief action too. So an agent never has *no action* -- but a thief
        can have no legal **move**, which is a capture and is :meth:`boxed_in`'s question.
        """
        blocked = set(barriers)
        out = [
            m
            for m in ORTHOGONAL
            if self.in_bounds(self.apply(cell, m)) and self.apply(cell, m) not in blocked
        ]
        return [*out, STAY]

    def boxed_in(self, cell: Cell, barriers: Iterable[Cell]) -> bool:
        """True when every orthogonal neighbour is a barrier or off the board (rule 47).

        Staying still does not rescue the thief -- the rule is about movement.
        """
        blocked = set(barriers)
        return all(n in blocked for n in self.neighbours(cell))

    def barrier_targets(self, cell: Cell, barriers: Iterable[Cell]) -> list[Cell]:
        """Where the cop standing on ``cell`` may place a barrier: its own cell, or one step
        orthogonally -- on the board, and not already barriered.

        Placing on its own cell is legal and is how a cop walls a corridor behind itself.
        Placing on the thief's current cell is a capture (rule 46), which the cop cannot know
        in advance under hidden positions: it is a gamble the thief must answer honestly.
        """
        blocked = set(barriers)
        candidates = [cell, *self.neighbours(cell)]
        return [c for c in candidates if self.in_bounds(c) and c not in blocked]
