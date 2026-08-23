"""One peer's own half of a kit sub-game -- local truth only.

Port of the kit's ``sparring/rules/engine.py`` (fact sheet D §1.3, §2.3, §3). The book's model
is hidden positions, so there is no referee here and no shared board: this object knows our own
position, the PUBLIC barrier list (the cop must declare every placement truthfully), and the
rival's last transmitted scent field. It never holds the rival's position, which is why
``info_mode: belief`` is structural under reference-v3 rather than a promise.

Adjudication is therefore distributed. The cop cannot know it captured anyone -- it claims a
cell and the thief answers. A barrier on the thief's own cell (rule 46) and a thief with no
legal move (rule 47) are endings only the THIEF can see, so :meth:`SubGameEngine.self_captured`
returns None for the police seat by construction.

Two departures from the kit, both deliberate:

* the three ceilings are keyword-only and have **no defaults** -- CLAUDE.md rule 1 forbids a
  game number in ``src/``, so ``max_steps``/``survival_threshold``/``barriers_max`` must come
  from config at every construction site;
* ``barriers`` is a ``set`` of all known cells (ours plus the opponent's declared ones), which
  deduplicates for free and matches the ``frozenset`` the strategy bridge is handed.
"""

from __future__ import annotations

from typing import Any

from pursuit.kit import engine_terminal as terminal
from pursuit.kit.board import STAY, Board, Cell, IllegalMove
from pursuit.kit.outcome import Outcome, Role

__all__ = ["IllegalMove", "SubGameEngine"]

CEILING_FIELDS = ("max_steps", "survival_threshold", "barriers_max")


def _ceiling(name: str, value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be int, got {type(value).__name__!r}")
    if value < 0:
        raise ValueError(f"{name} must not be negative, got {value}")
    return value


class SubGameEngine:
    """The local half of one sub-game. Fresh per sub-game -- never reused across them."""

    def __init__(
        self,
        board: Board,
        role: Role | str,
        position: Cell,
        trail: Any,
        *,
        max_steps: int,
        survival_threshold: int,
        barriers_max: int,
    ) -> None:
        """Build the local half-engine.

        ``trail`` is the scent Trail this seat advances once per own half-turn. It is held, not
        called, here: the turn loop owns that cadence, and typing it loosely keeps the rules
        layer independent of which scent model was locked.

        Raises
        ------
        TypeError
            If a ceiling is not an int, or ``role`` is not a Role.
        ValueError
            If ``position`` is off the board or a ceiling is negative.
        """
        self.board = board
        self.role = Role(role)
        self.trail = trail
        self.max_steps = _ceiling("max_steps", max_steps)
        self.survival_threshold = _ceiling("survival_threshold", survival_threshold)
        self.barriers_max = _ceiling("barriers_max", barriers_max)
        cell = (int(position[0]), int(position[1]))
        if not board.in_bounds(cell):
            raise ValueError(f"start position {list(cell)} is off a {board.size}x{board.size} board")
        self.position: Cell = cell
        self.barriers: set[Cell] = set()
        self.rival_scent: dict[str, float] = {}
        #: The cell the cop last CLAIMED -- on the reference wire, its own current cell.
        self.rival_claim: Cell | None = None
        self.barriers_placed = 0
        self.opponent_barriers = 0
        self.step = 0
        #: A barrier was placed this turn, so the move that follows it must be STAY.
        self._owes_stay = False

    # --- what we are allowed to do -------------------------------------------------------

    def legal_moves(self) -> list[str]:
        """Our legal action tokens from where we stand, STAY last."""
        return self.board.legal_moves(self.position, self.barriers)

    def barrier_targets(self) -> list[Cell]:
        """Where we may place a barrier: empty for the thief, and empty once the quota is spent."""
        if self.role is not Role.POLICE or self.barriers_placed >= self.barriers_max:
            return []
        return self.board.barrier_targets(self.position, self.barriers)

    def place_own_barrier(self, cell: Cell) -> None:
        """Only the cop, only within one orthogonal step, only inside the signed quota.

        Raises
        ------
        IllegalMove
            If we are the thief, or ``cell`` is not a current barrier target.
        """
        if self.role is not Role.POLICE:
            raise IllegalMove("only the cop places barriers")
        cell = (int(cell[0]), int(cell[1]))
        if cell not in self.barrier_targets():
            raise IllegalMove(f"{list(cell)} is not a legal barrier target from "
                              f"{list(self.position)}")
        self.barriers.add(cell)
        self.barriers_placed += 1
        self._owes_stay = True

    def apply_own_move(self, token: str) -> None:
        """Move us, after any barrier for this turn has been placed.

        Raises
        ------
        IllegalMove
            If ``token`` is off the board, into a barrier, or is anything but STAY on a turn
            we spent placing a barrier (book ch.3: a barrier costs the movement).
        """
        if self._owes_stay and token != STAY:
            raise IllegalMove(f"a barrier is placed only in a turn where the cop forgoes "
                              f"movement -- pair it with {STAY}, not {token!r}")
        if token not in self.legal_moves():
            raise IllegalMove(f"{token!r} is not legal from {list(self.position)} -- "
                              f"legal here: {self.legal_moves()}")
        self.position = self.board.apply(self.position, token)
        self._owes_stay = False

    # --- what the opponent tells us ------------------------------------------------------

    def observe_barrier(self, cell: Cell | None) -> None:
        """Absorb the opponent's declared barrier. Public by rule; both sides must apply it.

        Raises
        ------
        IllegalMove
            If the declared cell is off the board, or the declaration would take the opponent
            past the signed quota -- which binds their declarations exactly as it binds our
            placements.
        """
        if cell is None:
            return
        cell = (int(cell[0]), int(cell[1]))
        if not self.board.in_bounds(cell):
            raise IllegalMove(f"declared barrier {list(cell)} is off the board")
        if cell in self.barriers:
            return
        if self.opponent_barriers >= self.barriers_max:
            raise IllegalMove(f"opponent barrier #{self.opponent_barriers + 1} at {list(cell)} "
                              f"exceeds the signed quota of {self.barriers_max}")
        self.barriers.add(cell)
        self.opponent_barriers += 1

    def observe_scent(self, grid: dict[str, float] | None) -> None:
        """Replace the rival field wholesale. ``{}`` is the not-transmitted convention: a no-op."""
        if grid:
            self.rival_scent = dict(grid)

    def answer_capture_claim(self, claim: Cell | None) -> dict | None:
        """The thief's obligatory honest answer (rules 21-22), or None when nothing is owed."""
        return terminal.capture_answer(self.role, self.position, claim)

    # --- what ends it --------------------------------------------------------------------

    def self_captured(self) -> Outcome | None:
        """Terminal conditions only the thief can see: walled in place (46), or trapped (47)."""
        return terminal.self_captured(self.board, self.role, self.position, self.barriers)

    def survived(self) -> bool:
        """True once the thief has reached the survival threshold. Claimed, never inferred."""
        return terminal.survived(self.role, self.step, self.survival_threshold)

    def state_string(self) -> str:
        """The sealed ``state`` field -- OUR OWN position only, never the rival's."""
        return terminal.state_string(self.board, self.position, self.barriers)
