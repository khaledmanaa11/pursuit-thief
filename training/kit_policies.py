"""The arena's policies: the kit's three sparring brains, re-implemented, plus the adapter
that lets any of our `BrainBase` movers play under the kit's rules.

THE PORTS ARE FAITHFUL TO `sparring/policies/{greedy,random_walk}.py`, INCLUDING THEIR
TIE-BREAKS. Each reads only the rival's transmitted smell grid (never the public cell the
`KitView` also carries), scores exactly the quantity the kit scores, and breaks every tie
by the move's own wire name in ascending order -- `MOVE:E < MOVE:N < MOVE:S < MOVE:W <
STAY` -- so a seeded arena game against them replays the game the kit's peer would play.
The two documented numbers they carry (`exit_bonus = 0.5`, `barrier_probability = 0.15`)
are the kit's own, quoted with their provenance, and are not ours to tune.

`BrainPolicy` is the other direction: it shows a `BrainBase` the `GameState` it expects,
reads back its `Decision`, and maps that onto the successor the arena offered -- counting
every fallback, exactly as `kit/bridge_actions.to_wire` does on the wire.
"""

from __future__ import annotations

import random

from pursuit.kit.bridge_physics import hottest, manhattan, token_for
from pursuit.shared.state import GameState
from pursuit.strategy.base import Observation
from pursuit.strategy.kitgame import COP, THIEF, KitPosition, barrier_placed
from training.kit_arena import KitView

#: The kit's `GreedyEvade.exit_bonus` ("a round, documented number; nothing was fitted").
EXIT_BONUS = 0.5
#: The kit's `RandomWalk.barrier_probability` ("illustrative rather than tuned").
BARRIER_PROBABILITY = 0.15


def moved_to(view: KitView, child: KitPosition) -> tuple:
    """The mover's cell in `child`."""
    return child.thief if view.seat == THIEF else child.cop


def token_of(view: KitView, child: KitPosition) -> str:
    """The wire token that reaches `child` from `view.pos` (STAY for a barrier turn)."""
    own = view.pos.thief if view.seat == THIEF else view.pos.cop
    return token_for(own, moved_to(view, child)) or "STAY"


def exits(view: KitView, cell: tuple) -> int:
    """Free orthogonal neighbours of `cell` under the current walls (the kit's `exits`)."""
    from pursuit.kit.board import Board

    return len([n for n in Board(view.rules.board_size).neighbours(cell)
                if n not in view.pos.barriers])


def _sweep(view: KitView) -> tuple:
    """The kit's lawnmower target before any scent has been seen."""
    n, step = view.rules.board_size, view.pos.step
    row, col = (step // n) % n, step % n
    return (row, col if row % 2 == 0 else n - 1 - col)


def _best_move(view: KitView, score) -> KitPosition:
    moves = [c for c in view.legal if barrier_placed(view.pos, c) is None]
    return min(moves, key=lambda c: (-score(moved_to(view, c)), token_of(view, c)))


class GreedyEvade:
    """Thief: maximise Manhattan distance from the rival's hottest trace, keeping exits."""

    name = "greedy_evade"

    def decide(self, view: KitView, rng: random.Random) -> KitPosition:
        threat = hottest(view.rival_smell)

        def score(cell: tuple) -> float:
            away = manhattan(cell, threat) if threat else 0
            return away + EXIT_BONUS * exits(view, cell)

        return _best_move(view, score)


class GreedyChase:
    """Cop: walk toward the hottest trace; wall it when it is orthogonally adjacent."""

    name = "greedy_chase"

    def decide(self, view: KitView, rng: random.Random) -> KitPosition:
        target = hottest(view.rival_smell) or _sweep(view)
        adjacent = manhattan(view.pos.cop, target) == 1
        if view.pos.barriers_left > 0 and target != view.pos.cop and adjacent:
            for child in view.legal:
                if barrier_placed(view.pos, child) == target:
                    return child
        return _best_move(view, lambda cell: -manhattan(cell, target))


class RandomWalk:
    """Uniform over sorted legal actions; the cop sometimes walls a random target."""

    name = "random_walk"

    def decide(self, view: KitView, rng: random.Random) -> KitPosition:
        walls = [c for c in view.legal if barrier_placed(view.pos, c) is not None]
        moves = [c for c in view.legal if barrier_placed(view.pos, c) is None]
        if view.seat == COP and walls and rng.random() < BARRIER_PROBABILITY:
            chosen = rng.choice(sorted(walls, key=lambda c: barrier_placed(view.pos, c)))
            if barrier_placed(view.pos, chosen) != view.pos.cop or len(moves) > 1:
                return chosen
        return rng.choice(sorted(moves, key=lambda c: token_of(view, c)))


class BrainPolicy:
    """Any `BrainBase` mover, shown the `GameState` it expects and mapped back to a child.

    `state.turn` is the 1-based step being played, the kit bridge's convention.
    """

    def __init__(self, brain, seat: str, game_params, name: str | None = None) -> None:
        if seat not in (THIEF, COP):
            raise ValueError(f"BrainPolicy: seat must be 'thief' or 'cop', got {seat!r}")
        self.brain, self.seat, self.game_params = brain, seat, game_params
        self.name = name or type(brain).__name__
        self.fallbacks = 0

    def decide(self, view: KitView, rng: random.Random) -> KitPosition:
        pos = view.pos
        state = GameState(cop=pos.cop, thief=pos.thief, barriers=pos.barriers,
                          barriers_placed=self.game_params.barrier_quota - pos.barriers_left,
                          turn=pos.step + 1)
        own, target = (pos.thief, pos.cop) if self.seat == THIEF else (pos.cop, pos.thief)
        obs = Observation(own_cell=own, target_cell=target, blocked_mask=0,
                          barriers_used=state.barriers_placed, turn_index=state.turn)
        decision = self.brain._decide_move(obs, state)  # noqa: SLF001 (BrainBase's own seam)
        return self._match(view, decision)

    def _match(self, view: KitView, decision) -> KitPosition:
        """The offered child the decision names, else the nearest legal move (counted)."""
        if decision.barrier is not None:
            for child in view.legal:
                if barrier_placed(view.pos, child) == tuple(decision.barrier):
                    return child
            self.fallbacks += 1
        moves = [c for c in view.legal if barrier_placed(view.pos, c) is None]
        for child in moves:
            if moved_to(view, child) == tuple(decision.move):
                return child
        self.fallbacks += 1
        return min(moves, key=lambda c: (manhattan(moved_to(view, c), tuple(decision.move)),
                                         token_of(view, c)))
