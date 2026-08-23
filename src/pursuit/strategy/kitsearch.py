"""Depth-limited minimax over `kitgame` with alpha-beta and iterative deepening.

One search serves both seats. The thief is the maximiser and the cop the minimiser of
`kitvalue.evaluate`, which is the same zero-sum number read from either side -- so the cop
that searches here is exactly the opponent the thief is defending against, and a thief
that survives its own chaser in the arena has survived a worst-case reply within the
horizon rather than a heuristic one.

WHY ITERATIVE DEEPENING AGAINST A DEADLINE. The league budget is the sender's wait
(`kit.json` `budgets.turn_timeout`, 180 s against the book's 30 s), and our own per-turn
allowance is `strategy.json`'s `max_decision_ms`. A fixed depth would either waste the
allowance on quiet positions or blow it on a crowded one; deepening one ply at a time and
keeping the last COMPLETED depth's answer spends what the position needs and never returns
a half-searched ply. Depth 1 always completes, so there is always an answer.

The deadline is checked by node count, not per node, so the clock is read a few hundred
times per decision rather than tens of thousands. Nothing here reads a game number: the
ceilings ride on `KitRules` and the budget is the caller's.
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass

from pursuit.strategy.kitgame import COP, THIEF, KitPosition, KitRules, successors
from pursuit.strategy.kitvalue import TERMINAL, EvalWeights, evaluate, terminal_value

#: Nodes expanded between two clock reads. Engineering constant, not a game value.
CLOCK_EVERY = 256

#: Wider than any value the evaluation can produce, so the first child always narrows it.
INFINITY = 2.0 * TERMINAL


class OutOfTimeError(Exception):
    """Raised inside a ply when the deadline passes; caught by `search`, never escapes."""


@dataclass(frozen=True)
class SearchResult:
    """The root choice, its minimax value, and how deep the completed search went."""

    choice: KitPosition
    value: float
    depth: int
    nodes: int


class Searcher:
    """One seat's alpha-beta searcher over `KitRules`, with its own tie-break stream."""

    def __init__(self, rules: KitRules, *, weights: EvalWeights | None = None,
                 rng: random.Random | None = None, clock=time.monotonic) -> None:
        self.rules = rules
        self.weights = weights if weights is not None else EvalWeights()
        self.rng = rng if rng is not None else random.Random()
        self.clock = clock
        self.nodes = 0
        self._deadline = float("inf")

    def search(self, root: KitPosition, *, budget_seconds: float,
               max_depth: int) -> SearchResult:
        """Deepen from one ply up to `max_depth`, returning the last completed depth.

        Raises ValueError for a terminal root (nothing to choose) or a non-positive depth.
        """
        if root.terminal:
            raise ValueError("search: the root position is already over")
        if max_depth < 1:
            raise ValueError(f"search: max_depth must be >= 1, got {max_depth}")
        self.nodes = 0
        self._deadline = self.clock() + budget_seconds
        children = self._ordered(root)
        best = SearchResult(children[0], evaluate(children[0], self.rules, self.weights), 0, 0)
        for depth in range(1, max_depth + 1):
            try:
                best = self._root_ply(root, children, depth)
            except OutOfTimeError:
                break
            if abs(best.value) >= TERMINAL - self.rules.max_steps - 1:
                break  # a forced ending inside the horizon: deeper plies cannot change it
        return best

    def _root_ply(self, root: KitPosition, children: list, depth: int) -> SearchResult:
        """One full-width ply at the root, ties broken by the seeded stream."""
        maximising = root.to_move == THIEF
        best_value = -INFINITY if maximising else INFINITY
        best_children: list[KitPosition] = []
        alpha, beta = -INFINITY, INFINITY
        for child in children:
            value = self._minimax(child, depth - 1, alpha, beta)
            if value == best_value:
                best_children.append(child)
            elif (value > best_value) if maximising else (value < best_value):
                best_value, best_children = value, [child]
            if maximising:
                alpha = max(alpha, best_value)
            else:
                beta = min(beta, best_value)
        return SearchResult(self.rng.choice(best_children), best_value, depth, self.nodes)

    def _minimax(self, pos: KitPosition, depth: int, alpha: float, beta: float) -> float:
        self.nodes += 1
        if self.nodes % CLOCK_EVERY == 0 and self.clock() >= self._deadline:
            raise OutOfTimeError
        ended = terminal_value(pos)
        if ended is not None:
            return ended
        if depth == 0:
            return evaluate(pos, self.rules, self.weights)
        if pos.to_move == THIEF:
            value = -INFINITY
            for child in self._ordered(pos):
                value = max(value, self._minimax(child, depth - 1, alpha, beta))
                alpha = max(alpha, value)
                if alpha >= beta:
                    break
            return value
        value = INFINITY
        for child in self._ordered(pos):
            value = min(value, self._minimax(child, depth - 1, alpha, beta))
            beta = min(beta, value)
            if alpha >= beta:
                break
        return value

    def _ordered(self, pos: KitPosition) -> list:
        """Successors, most promising first, so alpha-beta cuts early.

        Endings lead for whoever benefits; then the cop prefers closing the Manhattan gap and
        walling next to the thief, the thief prefers widening it. Cheap on purpose -- a static
        evaluation per child would cost more than the ordering saves.
        """
        children = successors(pos, self.rules)
        if pos.to_move == COP:
            return sorted(children, key=_cop_key)
        return sorted(children, key=_thief_key)


def _manhattan(pos: KitPosition) -> int:
    return abs(pos.thief[0] - pos.cop[0]) + abs(pos.thief[1] - pos.cop[1])


def _cop_key(child: KitPosition) -> tuple:
    return (not child.captured, _manhattan(child))


def _thief_key(child: KitPosition) -> tuple:
    return (child.captured, not child.survived, -_manhattan(child))
