"""Static evaluation of a `KitPosition` from the THIEF's side; the cop negates it.

What a search's horizon cannot see, this function has to say. Pursuit theory on grids fixes
the shape of it (docs/research/PURSUIT-AND-EVASION-STRATEGY.md, and `strategy/weights.py`'s
prior for the v1.00 mover): a single cop never corners a perfect evader on an open grid -- the
grid's cop number is two -- so the cop's only path to a capture is STRUCTURAL, walling the
thief's component down until it is a tree and then herding along it. The thief's value is
therefore mostly about ROOM: the cells it reaches before the cop (Voronoi territory), the
cycles its component still has, the exits from the cell it stands on, and the rings of board
between it and an edge, where two or three barriers finish it. Distance matters too, but as
a tactical margin the search already enforces (two cells after the thief's move), not as the
objective.

The weights are an engineering prior on the same footing as `weights.PRIOR`: hand-set,
documented, overridable through `EvalWeights`, and never a game parameter. The two terminal
magnitudes are ordering devices -- any finite feature sum is smaller than `TERMINAL`, and a
capture counts the step so a search prefers a later capture to an earlier one and an earlier
survival to a later one.

Every graph quantity is read through `strategy/graphcache`, which memoises on the barrier set:
the dozens of leaves one decision expands share a handful of distinct boards.
"""

from __future__ import annotations

from dataclasses import dataclass

from pursuit.strategy.graphcache import distances, loops, passable, region
from pursuit.strategy.kitgame import KitPosition, KitRules

#: Larger than any feature sum a 7x7 board can produce; see the module docstring.
TERMINAL = 10_000.0


@dataclass(frozen=True)
class EvalWeights:
    """Thief-perspective weights. Positive means "good for the thief"."""

    distance: float = 1.0        # BFS thief->cop, per cell, capped at `distance_cap`
    distance_cap: int = 6
    territory: float = 0.35      # per cell strictly nearer the thief than the cop
    cop_territory: float = 0.10  # per cell strictly nearer the cop (subtracted)
    exits: float = 1.5           # per free orthogonal neighbour of the thief's cell
    ring: float = 1.0            # per ring of board between the thief and the nearest edge
    cycles: float = 0.6          # per cycle in the thief's component, capped at `cycle_cap`
    cycle_cap: int = 12
    sealed_off: float = 40.0     # the cop cannot reach the thief's component at all
    region: float = 0.25         # per cell of the thief's component, when sealed off


PRIOR = EvalWeights()


def terminal_value(pos: KitPosition) -> float | None:
    """The value of an ended position, or None while it is still being played."""
    if pos.captured:
        return -TERMINAL + pos.step
    if pos.survived:
        return TERMINAL - pos.step
    return None


def ring(cell, board_size: int) -> int:
    """How many rings of board lie between `cell` and the nearest edge (0 on the edge)."""
    row, col = cell
    return min(row, col, board_size - 1 - row, board_size - 1 - col)


def features(pos: KitPosition, rules: KitRules) -> dict:
    """The raw, unweighted quantities `evaluate` combines -- exposed for tests and reports."""
    cells = passable(pos.barriers, rules.board_size)
    from_thief = distances(cells, pos.thief)
    from_cop = distances(cells, pos.cop)
    own = cop = 0
    for cell in cells:
        mine, theirs = from_thief.get(cell), from_cop.get(cell)
        if mine is None and theirs is None:
            continue
        if theirs is None or (mine is not None and mine < theirs):
            own += 1
        elif mine is None or theirs < mine:
            cop += 1
    component = region(cells, pos.thief)
    return {
        "distance": from_thief.get(pos.cop),
        "territory": own,
        "cop_territory": cop,
        "exits": sum(1 for n in _neighbours(pos.thief) if n in cells),
        "ring": ring(pos.thief, rules.board_size),
        "cycles": loops(component),
        "region": len(component),
    }


def evaluate(pos: KitPosition, rules: KitRules, weights: EvalWeights = PRIOR) -> float:
    """Thief-perspective value of `pos`: a terminal magnitude, or the weighted feature sum."""
    ended = terminal_value(pos)
    if ended is not None:
        return ended
    f = features(pos, rules)
    if f["distance"] is None:
        return weights.sealed_off + weights.region * f["region"] + weights.exits * f["exits"]
    return (
        weights.distance * min(f["distance"], weights.distance_cap)
        + weights.territory * f["territory"]
        - weights.cop_territory * f["cop_territory"]
        + weights.exits * f["exits"]
        + weights.ring * f["ring"]
        + weights.cycles * min(f["cycles"], weights.cycle_cap)
    )


def _neighbours(cell) -> tuple:
    """The four orthogonal cells around `cell`, bounds unchecked (membership tests do that)."""
    row, col = cell
    return ((row - 1, col), (row + 1, col), (row, col - 1), (row, col + 1))
