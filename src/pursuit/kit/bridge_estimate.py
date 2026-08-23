"""Regime B's two readings of the rival smell grid: a placeholder cell, and a likelihood.

Split out of `brain_bridge.py` at the 150-code-line ceiling (Segal Table 5) when the
Regime-A path landed beside them. Both are pure functions of a belief map and a grid --
they hold no bridge state -- and both are what the bridge falls back on ONLY when the wire
has not given the rival's exact cell this turn (`bridge_physics.rival_cell` returned None).

WHAT THE ESTIMATE IS FOR. `GameState` requires both cells and under Regime B we have one of
them. The other carries OUR OWN ESTIMATE -- the belief argmax, or the hottest smelled cell
when no belief map exists -- never a truth, because none arrived. `BeliefAdapter.decide`
overwrites that field with a cell sampled from the posterior before the brain sees the
state, so the placeholder is read by nothing that scores a move.

THE SMELL GRID IS FOLDED AS A LIKELIHOOD, BEFORE `decide()`. The inbound grid REPLACES the
rival field wholesale (contracts Sec5), so it is evidence about where the rival stood when
it emitted; folding it before `decide()` lets the adapter's own `predict()` carry it forward
one joint turn. The weighting is `bridge_physics.smell_likelihood`'s -- a neutral 1.0 grid
with `belief.json`'s `scent_likelihood.weight` times the normalised intensity on top -- so
no cell is ever zeroed and an empty grid is an exact no-op.
"""

from __future__ import annotations

from pursuit.kit.bridge_physics import Coord, hottest, smell_likelihood


def estimate(belief, rival_smell: dict[Coord, float], own_cell: Coord) -> Coord:
    """Our own best guess at the rival's cell -- never a truth (module docstring).

    Belief argmax first; else the hottest smelled cell; else our own cell, the one cell we
    are certain is on the board and not a barrier.
    """
    if belief is not None:
        return belief.argmax()
    return hottest(rival_smell) or tuple(own_cell)


def fold_smell(belief, rival_smell: dict[Coord, float], board_size: int, weight: float) -> None:
    """Multiply the rival smell grid into `belief` as a likelihood.

    A `None` belief (a raw brain) has no map to fold into and is skipped; an empty grid is
    skipped too, which is what `smell_likelihood` would have made of it anyway. Raises
    ValueError through `smell_likelihood` on a non-positive `weight`, a negative intensity,
    or a cell outside the board.
    """
    if belief is None or not rival_smell:
        return
    belief.update(smell_likelihood(rival_smell, board_size, weight))
