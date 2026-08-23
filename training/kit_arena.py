"""Play one sub-game under the league kit's rules, between two policies, and record it.

The arena for everything built against `reference-v3`: a full-information, thief-first,
sequential game over `strategy/kitgame`'s successor functions, which are the same physics
the kit brains search. It is the physics AUTHORITY here, not the policies -- a policy hands
back one of the successors it was offered, and anything else is an `IllegalChoiceError`, the way
the kit engine raises `IllegalMove` on a move it did not list.

WHAT A POLICY SEES is the legitimate wire information set (fact sheet D §7) plus the two
facts the wire makes public in practice: the cop's cell (its `capture_claim` names it every
turn) and the thief's cell (the maximum of the smell grid it must transmit). Both ride on the
`KitPosition` inside the `KitView`, and the rival's actual transmitted smell grid rides
beside them so a scent-reading policy -- the kit's own greedy pair, or our v1.00 bridge --
plays exactly what it would play on the wire. Each seat advances its own `Trail` once per
own action, the cadence `kit/turn.take_turn` uses.

Training tooling only: nothing under `src/pursuit/` imports this package.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from pursuit.kit.scent import Trail, parse_smell_grid
from pursuit.strategy.kitgame import COP, THIEF, KitPosition, KitRules, successors

CAPTURE = "capture"
SURVIVAL = "survival"
OTHER = {THIEF: COP, COP: THIEF}


class IllegalChoiceError(Exception):
    """A policy returned a position that was not among the successors it was offered."""


@dataclass(frozen=True)
class KitView:
    """One decision's information: the public position, the legal successors, the rival's
    last transmitted smell grid (absolute `(row, col)` keys), and the ceilings."""

    pos: KitPosition
    legal: tuple
    rival_smell: dict
    rules: KitRules

    @property
    def seat(self) -> str:
        return self.pos.to_move


class Policy(Protocol):
    """Deterministic given its rng, which is what makes a seeded arena reproducible."""

    name: str

    def decide(self, view: KitView, rng: random.Random) -> KitPosition: ...


@dataclass(frozen=True)
class KitRecord:
    """One finished sub-game: who won, how many thief moves it lasted, every node visited."""

    outcome: str
    rounds: int
    positions: tuple

    @property
    def captured(self) -> bool:
        return self.outcome == CAPTURE


def seat_rng(seed: int, seat: str) -> random.Random:
    """One stream per seat per game, seeded as text so the two can never collide."""
    return random.Random(f"{seed}:{seat}")


def play_kit_game(thief: Policy, cop: Policy, rules: KitRules, start: KitPosition, *,
                  seed: int, trail_factory: Callable[[], Trail]) -> KitRecord:
    """Play from `start` to an ending. Raises IllegalChoiceError on a policy that cheats, and
    ValueError when `start` is already over or the thief is not on move.

    The loop is bounded by the survival threshold the successors enforce: every thief action
    advances `step`, and `step >= survival_threshold` is an ending.
    """
    if start.terminal or start.to_move != THIEF:
        raise ValueError("play_kit_game: start must be a live position with the thief to move")
    policies = {THIEF: thief, COP: cop}
    rngs = {seat: seat_rng(seed, seat) for seat in (THIEF, COP)}
    trails = {seat: trail_factory() for seat in (THIEF, COP)}
    smell: dict = {THIEF: {}, COP: {}}
    pos, visited = start, [start]
    while not pos.terminal:
        seat = pos.to_move
        legal = tuple(successors(pos, rules))
        view = KitView(pos=pos, legal=legal, rival_smell=smell[OTHER[seat]], rules=rules)
        choice = policies[seat].decide(view, rngs[seat])
        if choice not in legal:
            raise IllegalChoiceError(f"{policies[seat].name} ({seat}) returned a position that is "
                                f"not a legal successor at step {pos.step}")
        pos = choice
        own = pos.thief if seat == THIEF else pos.cop
        smell[seat] = parse_smell_grid(trails[seat].full_turn(own))
        visited.append(pos)
    outcome = CAPTURE if pos.captured else SURVIVAL
    return KitRecord(outcome=outcome, rounds=pos.step, positions=tuple(visited))


def trail_factory_from(terms, scent_model: str) -> Callable[[], Trail]:
    """A fresh-`Trail` factory from the signed kit terms (`KitTerms`) and the locked model."""

    def build() -> Trail:
        return Trail(scent_model, terms.board_size, field_size=terms.smell_grid_size,
                     emit_intensity=terms.emit_intensity, decay_per_step=terms.decay_per_step,
                     min_center_intensity=terms.min_center_intensity)

    return build
