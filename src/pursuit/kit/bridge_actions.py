"""One half-turn's two translations: run the brain, then speak the kit's wire.

Split out of `brain_bridge.py` at the 150-code-line ceiling (Segal Table 5).
Both functions are free of the bridge's own state -- `run_brain` takes the
collaborators it needs and `to_wire` reports its fallbacks in the returned
`WireAction` rather than mutating a counter -- so each is testable against a
fake brain with no `AgentConfig` anywhere in sight.

WHY EVERY ADAPTATION IS COUNTED. Our brain and the kit engine disagree about
nothing on paper, but a disagreement in practice (an unreachable destination,
a barrier the kit did not offer) is silently survivable: we substitute a legal
action and play on. That is the right behaviour and the wrong thing to leave
invisible -- an agent quietly falling back every turn is playing a different
policy from the one that was tested. Both counts ride back to the caller, and
`series.py` writes them into the sub-game summary.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, replace

from pursuit.kit.bridge_physics import (
    STAY,
    Coord,
    nearest_legal_token,
    token_for,
)
from pursuit.shared.inference import NO_EVIDENCE, Inference
from pursuit.shared.state import GameState
from pursuit.strategy.base import Decision, Observation
from pursuit.strategy.beliefadapter import BeliefAdapter

_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class WireAction:
    """What one `Decision` becomes on the kit's wire, and what it cost.

    `fallbacks` and `dropped_barriers` are per-call deltas, not running
    totals: the caller owns the game-long counters, so this object stays a
    pure function's return value.
    """

    token: str
    barrier: Coord | None
    fallbacks: int = 0
    dropped_barriers: int = 0


def run_brain(
    brain,
    *,
    state: GameState,
    inference: Inference | None,
    own_cell: Coord,
    estimate: Coord,
    step: int,
    barriers_placed: int,
    scent_field,
    rules,
    rival_cell: Coord | None = None,
    opponent: str | None = None,
) -> Decision:
    """This turn's `Decision`: Regime A on a known rival cell, else Regime B.

    REGIME A IS EXACT HERE, NOT SAMPLED. On the reference wire the rival's
    cell is public in practice (the cop's `capture_claim` names its own cell;
    the thief's smell grid peaks on its own cell), and the kit's order is
    sequential -- the rival has ALREADY acted when we decide. So the adapter's
    Regime-A pipeline, which predicts the rival one joint turn ahead and then
    samples, would blur a fact into a guess; instead the belief map is
    collapsed onto the cell (so the hint planner reads the truth) and the
    wrapped brain is handed the exact state directly.

    Without `rival_cell` a `BeliefAdapter` is called with `known_cell=None`
    (Regime B) and a raw brain gets the `Observation` shape
    `network/turn_language.choose_destination` builds, with `target_cell` =
    `estimate`, our own guess. Raises ValueError when `rival_cell` arrives
    without `opponent` naming the seat it belongs to.
    """
    if rival_cell is not None:
        if opponent not in ("cop", "thief"):
            raise ValueError(f"run_brain: a known rival cell needs its seat, got {opponent!r}")
        inner = brain
        if isinstance(brain, BeliefAdapter):
            brain.belief.observe_exact(tuple(rival_cell))
            inner = brain.brain
        exact = replace(state, **{opponent: tuple(rival_cell)})
        obs = Observation(own_cell=own_cell, target_cell=tuple(rival_cell), blocked_mask=0,
                          barriers_used=barriers_placed, turn_index=step)
        return inner._decide_move(obs, exact)  # noqa: SLF001 (BrainBase's own seam)
    if isinstance(brain, BeliefAdapter):
        return brain.decide(
            state,
            inference if inference is not None else NO_EVIDENCE,
            scent_field,
            rules,
            known_cell=None,
        )
    obs = Observation(
        own_cell=own_cell,
        target_cell=estimate,
        blocked_mask=0,
        barriers_used=barriers_placed,
        turn_index=step,
    )
    return brain._decide_move(obs, state)  # noqa: SLF001 (BrainBase's own seam)


def to_wire(
    decision: Decision,
    *,
    role: str,
    own_cell: Coord,
    legal_tokens: tuple[str, ...],
    barrier_targets: tuple[Coord, ...],
) -> WireAction:
    """`decision` as a kit `(move token, barrier cell | None)` pair.

    Raises ValueError on empty `legal_tokens` -- the kit always offers at
    least `STAY`, so an empty set means the caller lost the observation, not
    that the board closed.
    """
    if not legal_tokens:
        raise ValueError("to_wire: the kit offered no legal move token")
    barrier, dropped = _barrier(decision.barrier, role=role, targets=barrier_targets)
    token, fallbacks = _token(decision.move, own_cell, legal_tokens)
    if barrier is not None and token != STAY:
        # Fact sheet D Sec1.3 rule 2: a barrier is placed only in a turn that
        # forgoes movement. Our own cop already returns `move == own_cell`
        # whenever it places, so this fires only on a brain that broke that.
        _log.warning("to_wire: a barrier at %s forces STAY over %s", barrier, token)
        token, fallbacks = STAY, fallbacks + 1
    return WireAction(token=token, barrier=barrier, fallbacks=fallbacks,
                      dropped_barriers=dropped)


def _barrier(
    cell: Coord | None, *, role: str, targets: tuple[Coord, ...]
) -> tuple[Coord | None, int]:
    """The brain's barrier if the kit offered that cell, else None and a drop.

    A thief never places (fact sheet D Sec1.3 rule 1), an exhausted quota
    makes `targets` empty (rule 4), and a cell the kit did not offer would
    come back as `IllegalMove` on arrival (rules 3 and 5). All three are
    dropped rather than argued with: the kit engine is the physics authority.
    """
    if cell is None:
        return None, 0
    if role != "cop" or tuple(cell) not in targets:
        _log.warning("to_wire: dropped barrier %s -- not a kit barrier target", cell)
        return None, 1
    return tuple(cell), 0


def _token(move: Coord, own_cell: Coord, legal: tuple[str, ...]) -> tuple[str, int]:
    """`move` as a legal kit token, falling back to the nearest legal one.

    A destination our brain reached by a rule the kit does not share -- or one
    the kit has since blocked -- yields the legal token landing closest to it
    (STAY last), and the fallback is counted.
    """
    token = token_for(own_cell, move)
    if token is not None and token in legal:
        return token, 0
    _log.warning("to_wire: %s is not a legal kit move from %s, falling back", move, own_cell)
    return nearest_legal_token(own_cell, move, legal), 1
