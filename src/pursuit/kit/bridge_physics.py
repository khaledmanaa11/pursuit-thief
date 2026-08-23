"""Pure wire<->internal translation the two bridge modules share.

Nothing here holds state or touches a brain: this is the arithmetic between
the kit's observation (`MOVE:N` tokens, `(row, col)` cells, an absolute smell
grid) and this project's own strategy layer.

THE COORDINATE CONVENTION IS CHECKED, NOT ASSUMED (contracts Sec1).
`shared/state.Coord` is `tuple[int, int]` read as **(row, col)**, origin
top-left, index base 0 -- `constants.Direction.NORTH` is `(-1, 0)` and
`shared/directions.Origin.TOP_LEFT` is what `game_params.json` ships as
`axis_origin_corner`. Fact sheet D Sec1.1 pins the kit to exactly that: cells
unpack as `r, c`, origin top-left, base 0, `MOVE:N` = `(-1, 0)`. The two
conventions are IDENTICAL, so the bridge re-orders nothing. `MOVE_DELTAS` is
built FROM `constants.Direction` rather than restated, so the five deltas
exist once in the tree and `test_bridge_physics` asserts the identity instead
of a reader having to trust this paragraph.

`STAY` is always legal for both roles and is always considered LAST, matching
the kit's own `legal_moves` ordering (fact sheet D Sec1.2) so a tie between a
real step and standing still never silently resolves to standing still.
"""

from __future__ import annotations

import logging

from pursuit.constants import Direction

_log = logging.getLogger(__name__)

Coord = tuple[int, int]
Grid = list[list[float]]

#: The kit's five move tokens (contracts Sec1), mapped to OUR own deltas.
STAY = "STAY"
MOVE_DELTAS: dict[str, Coord] = {
    "MOVE:N": Direction.NORTH.value,
    "MOVE:S": Direction.SOUTH.value,
    "MOVE:W": Direction.WEST.value,
    "MOVE:E": Direction.EAST.value,
    STAY: Direction.STAY.value,
}

#: Preference order for a fallback choice: the four steps, then STAY.
MOVE_ORDER: tuple[str, ...] = ("MOVE:N", "MOVE:S", "MOVE:W", "MOVE:E", STAY)

#: Our engine's seat names, keyed by every spelling a caller may hold: the
#: kit/`role.json` wire word ("police") and the engine word ("cop").
_ENGINE_ROLE = {"police": "cop", "cop": "cop", "thief": "thief"}

#: Neutral likelihood -- mirrors `strategy/belief_scent._NEUTRAL` exactly.
_NEUTRAL = 1.0

#: Slack under the fresh-emission intensity, for the model's 3-decimal rounding.
_FRESH_SLACK = 1e-6


def engine_role(role: str) -> str:
    """`"cop"` or `"thief"` for either spelling of a seat.

    Raises ValueError naming `role` for anything else -- a mistyped seat must
    not quietly become the opponent's.
    """
    try:
        return _ENGINE_ROLE[role]
    except KeyError:
        raise ValueError(
            f"engine_role: role must be one of {sorted(_ENGINE_ROLE)}, got {role!r}"
        ) from None


def manhattan(a: Coord, b: Coord) -> int:
    """L1 distance between two cells -- the kit's own distance for a chase."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def destination(own_cell: Coord, token: str) -> Coord:
    """Where `token` lands from `own_cell`. KeyError names an unknown token."""
    if token not in MOVE_DELTAS:
        raise KeyError(f"destination: unknown move token {token!r}")
    row, col = MOVE_DELTAS[token]
    return own_cell[0] + row, own_cell[1] + col


def token_for(own_cell: Coord, dest: Coord) -> str | None:
    """The token carrying `own_cell` to `dest`, or None when no single step
    does -- a diagonal, a jump, or an off-board cell all return None rather
    than being coerced into the nearest thing that fits."""
    delta = (dest[0] - own_cell[0], dest[1] - own_cell[1])
    for token, step in MOVE_DELTAS.items():
        if step == delta:
            return token
    return None


def nearest_legal_token(own_cell: Coord, intended: Coord, legal: tuple[str, ...]) -> str:
    """The legal token whose landing cell is closest to `intended`.

    Ties break by `MOVE_ORDER`, which puts STAY last: when a step and
    standing still are equally close, take the step. Raises ValueError on an
    empty `legal` (the kit always offers at least STAY) and KeyError on a
    token outside the kit's five.
    """
    if not legal:
        raise ValueError("nearest_legal_token: no legal move token was offered")
    return min(
        legal,
        key=lambda token: (manhattan(destination(own_cell, token), intended), _rank(token)),
    )


def _rank(token: str) -> int:
    """Position of `token` in `MOVE_ORDER`; KeyError on an unknown token."""
    if token not in MOVE_DELTAS:
        raise KeyError(f"nearest_legal_token: unknown move token {token!r}")
    return MOVE_ORDER.index(token)


def hottest(smell: dict[Coord, float]) -> Coord | None:
    """The strongest cell in a smell grid, or None when it is empty.

    Ties break lexicographically by `(row, col)`, matching the kit's own
    `rules/scent.hottest` (fact sheet D Sec7) so a seeded replay of a shared
    grid picks the same cell on both sides of the wire.
    """
    if not smell:
        return None
    return min(smell, key=lambda cell: (-smell[cell], cell[0], cell[1]))


def smell_likelihood(smell: dict[Coord, float], board_size: int, weight: float) -> Grid:
    """A Bayes likelihood grid over the rival's cell from one smell grid.

    `L(c) = 1.0 + weight * share(c)`, where `share` is the grid's intensities
    normalised to sum to 1. This is `strategy/belief_scent.scent_likelihood`'s
    convention verbatim -- neutral 1.0 everywhere, the weighted evidence ADDED
    on top of it -- so the two readings enter `BeliefMap.update` on the same
    scale and neither can zero a cell (BeliefMap invariant 2). An empty grid
    returns the all-neutral grid, which `update()` leaves the prior unchanged.

    Raises ValueError on a non-positive `weight`, a negative intensity, or a
    cell outside the board -- each naming the offending value.
    """
    if weight <= 0.0:
        raise ValueError(f"smell_likelihood: weight must be > 0, got {weight}")
    grid: Grid = [[_NEUTRAL] * board_size for _ in range(board_size)]
    total = 0.0
    for cell, value in smell.items():
        if not (0 <= cell[0] < board_size and 0 <= cell[1] < board_size):
            raise ValueError(f"smell_likelihood: {cell} is outside the {board_size}x{board_size} board")
        if value < 0.0:
            raise ValueError(f"smell_likelihood: negative intensity {value} at {cell}")
        total += value
    if total <= 0.0:
        return grid
    for cell, value in smell.items():
        grid[cell[0]][cell[1]] += weight * (value / total)
    return grid


def fresh_argmax(smell: dict[Coord, float], fresh: float) -> Coord | None:
    """The cell the rival stands on NOW, read from its own smell grid, or None.

    Under the reference model the emitting cell carries exactly `emit - decay` after the one
    decay that precedes transmission (`kit/scent.py`: 0.9 -> 0.8 under the signed terms), and
    every cell emitted on an earlier turn has decayed at least once more. So the grid's
    maximum equals `fresh` if and only if the sender emitted THIS turn, and it sits on the
    sender's current cell. A lower maximum means an absent or foreign model and the caller
    stays in Regime B. Raises ValueError on a non-positive `fresh`.
    """
    if fresh <= 0.0:
        raise ValueError(f"fresh_argmax: fresh intensity must be > 0, got {fresh}")
    cell = hottest(smell)
    if cell is None or smell[cell] < fresh - _FRESH_SLACK:
        return None
    return cell


def rival_cell(role: str, claim: Coord | None, smell: dict[Coord, float],
               fresh: float) -> Coord | None:
    """The opponent's EXACT cell this turn when the wire gives it away, else None.

    The thief reads the cop's `capture_claim` -- the cop's own current cell on every police
    turn (fact sheet D §3.2) -- and cross-checks it against the cop's fresh smell argmax,
    logging a disagreement (a cop whose claim and trail differ is lying about one of them).
    The cop reads the thief's fresh smell argmax. Raises ValueError on an unknown `role`.
    """
    seat = engine_role(role)
    smelled = fresh_argmax(smell, fresh)
    if seat == "thief" and claim is not None:
        cell = (int(claim[0]), int(claim[1]))
        if smelled is not None and smelled != cell:
            _log.warning("kit bridge: the cop claims %s but its trail is freshest at %s",
                         list(cell), list(smelled))
        return cell
    return smelled
