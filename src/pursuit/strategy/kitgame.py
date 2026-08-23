"""The league kit's sub-game as a search state: positions, successors, endings.

This is the ONE statement of the kit's sequential physics for everything that reasons
ahead -- the evader, the chaser and the training arena all expand positions through the
two successor functions here, so a disagreement between "what we search" and "what the
wire adjudicates" has exactly one place to be.

THE ORDER IS THIEF-FIRST AND SEQUENTIAL (fact sheet D §2.2). A round is one thief move
followed by one cop action, and the cop ACTS KNOWING where the thief went -- both cells are
public on the wire (`capture_claim` carries the cop's, the smell grid's maximum carries the
thief's), so this is a full-information game with a wall-building pursuer, not the hidden-
position game the book narrates. Three families of ending, all from `kit/engine_terminal`:

* co-location -- the cop's cell after its action is the thief's cell, which is what its
  `capture_claim` names (a cop that STAYs on a thief that stepped onto it has captured it);
* rule 46 -- a barrier placed on the thief's own cell;
* rule 47 -- every orthogonal neighbour of the thief blocked or off-board. A thief that moves
  INTO such a cell is captured on its own move (`self_captured` fires before the cop acts).

Survival is the thief's `step >= survival_threshold` after its OWN move (fact sheet D §3.7,
§8-H): the thief that completes move 35 has won before the cop takes its 35th action.

No game number lives here. The board size and the two ceilings arrive in `KitRules` from
config, and the barrier quota arrives as the cop's REMAINING count on the position.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from pursuit.kit.board import Board, Cell

THIEF = "thief"
COP = "cop"
SEATS = (THIEF, COP)


@dataclass(frozen=True)
class KitRules:
    """The three ceilings a search needs, read from `game_params.json` / `kit.json`."""

    board_size: int
    max_steps: int
    survival_threshold: int

    def __post_init__(self) -> None:
        for name in ("board_size", "max_steps", "survival_threshold"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"KitRules.{name} must be a positive int, got {value!r}")


@dataclass(frozen=True)
class KitPosition:
    """One node of the sequential game. `step` counts the thief's completed moves."""

    thief: Cell
    cop: Cell
    barriers: frozenset
    barriers_left: int
    step: int
    to_move: str
    captured: bool = False
    survived: bool = False

    def __post_init__(self) -> None:
        if self.to_move not in SEATS:
            raise ValueError(f"KitPosition.to_move must be one of {SEATS}, got {self.to_move!r}")
        if self.barriers_left < 0:
            raise ValueError(f"KitPosition.barriers_left must be >= 0, got {self.barriers_left}")

    @property
    def terminal(self) -> bool:
        """True once the sub-game has ended for either side."""
        return self.captured or self.survived


def free_neighbours(board: Board, cell: Cell, barriers: frozenset) -> list[Cell]:
    """Orthogonal neighbours of `cell` that are on the board and not barriers."""
    return [n for n in board.neighbours(cell) if n not in barriers]


def thief_successors(pos: KitPosition, rules: KitRules) -> list[KitPosition]:
    """Every position one legal thief action reaches, STAY last (the kit's ordering).

    Only rule 47 can end the game on the thief's own move (`engine_terminal.self_captured`).
    Stepping onto the cop is NOT marked here: co-location is adjudicated from the cop's claim,
    which names the cop's cell AFTER its own action -- so it is the cop's STAY in
    `cop_successors` that captures, and a search finds that one ply later.

    Raises ValueError when it is not the thief's move or the position is already over.
    """
    if pos.to_move != THIEF or pos.terminal:
        raise ValueError("thief_successors: not the thief's move, or the game is over")
    board = Board(rules.board_size)
    step = pos.step + 1
    out = []
    for token in board.legal_moves(pos.thief, pos.barriers):
        dest = board.apply(pos.thief, token)
        caught = board.boxed_in(dest, pos.barriers)
        won = (not caught) and step >= rules.survival_threshold
        out.append(replace(pos, thief=dest, step=step, to_move=COP, captured=caught,
                           survived=won))
    return out


def cop_successors(pos: KitPosition, rules: KitRules) -> list[KitPosition]:
    """Every position one legal cop action reaches: the moves first, then each barrier.

    A barrier is placed INSTEAD of moving (fact sheet D §1.3 rule 2), on the cop's own cell or
    one orthogonal step from it, and only while quota remains. Raises ValueError when it is
    not the cop's move or the position is already over.
    """
    if pos.to_move != COP or pos.terminal:
        raise ValueError("cop_successors: not the cop's move, or the game is over")
    board = Board(rules.board_size)
    out = []
    for token in board.legal_moves(pos.cop, pos.barriers):
        dest = board.apply(pos.cop, token)
        out.append(replace(pos, cop=dest, to_move=THIEF, captured=dest == pos.thief))
    if pos.barriers_left > 0:
        for target in board.barrier_targets(pos.cop, pos.barriers):
            walls = pos.barriers | {target}
            caught = target == pos.thief or board.boxed_in(pos.thief, walls)
            out.append(replace(pos, barriers=walls, barriers_left=pos.barriers_left - 1,
                               to_move=THIEF, captured=caught))
    return out


def successors(pos: KitPosition, rules: KitRules) -> list[KitPosition]:
    """Whichever seat is to move, its successors. Empty for a terminal position."""
    if pos.terminal:
        return []
    return thief_successors(pos, rules) if pos.to_move == THIEF else cop_successors(pos, rules)


def barrier_placed(before: KitPosition, after: KitPosition) -> Cell | None:
    """The one cell `after` walled that `before` had not, or None for a plain move."""
    added = after.barriers - before.barriers
    if not added:
        return None
    if len(added) != 1:
        raise ValueError(f"barrier_placed: {len(added)} barriers appeared in one action")
    return next(iter(added))


def opening(rules: KitRules, *, thief_start: Cell, cop_start: Cell, quota: int) -> KitPosition:
    """The signed opening: both starts from the terms, an empty board, the thief to move.

    Raises ValueError when a start is off the board or the two starts coincide -- a cop that
    opens on the thief has captured it before either moved, which no signed terms allow.
    """
    board = Board(rules.board_size)
    thief, cop = (int(thief_start[0]), int(thief_start[1])), (int(cop_start[0]), int(cop_start[1]))
    for name, cell in (("thief_start", thief), ("cop_start", cop)):
        if not board.in_bounds(cell):
            raise ValueError(f"opening: {name} {list(cell)} is off a {rules.board_size}x"
                             f"{rules.board_size} board")
    if thief == cop:
        raise ValueError(f"opening: both seats start on {list(thief)}")
    return KitPosition(thief=thief, cop=cop, barriers=frozenset(), barriers_left=quota,
                       step=0, to_move=THIEF)
