"""The two search brains for the league kit's rules: `KitEvader` and `KitChaser`.

Both are `BrainBase` movers and so plug into `registry.build_brain` by name (`kit_evader`,
`kit_chaser`) and ride the same `Observation`/`GameState` seam every other brain uses; the
kit bridge hands them the opponent's EXACT cell (`kit/bridge_actions.run_brain`'s Regime-A
path) and they reason over `kitgame`'s sequential physics from there. No language model is
reachable from this module (rule 25): the algorithm chooses every move.

THE TURN COUNTER CONVENTION. `GameState.turn` on the kit path is the 1-based step being
played (the bridge builds the state after `SubGamePeer.take_turn` has incremented it), so
the thief's completed moves are `turn - 1`; the v1.00 arena starts its counter at 0 and the
clamp below keeps that path meaningful too. The survival check in `kitgame` is against
completed moves plus one, exactly as `engine_terminal.survived` reads its own counter.

BUDGET AND DEPTH. The per-turn allowance is `strategy.json` `max_decision_ms` -- the leaf
that file already carries for exactly this purpose and that nothing else in the live path
reads -- so raising it for the kit brains changes no v1.00 behaviour. `MAX_DEPTH` is the
deepening ceiling, an engineering constant: fourteen plies is seven full rounds, beyond
which the evaluation's structural terms dominate anything the horizon adds.
"""

from __future__ import annotations

import random

from pursuit.constants import MoveSource
from pursuit.shared.config import GameParams
from pursuit.shared.state import GameState
from pursuit.strategy.base import BrainBase, Decision, Observation
from pursuit.strategy.kitgame import COP, THIEF, KitPosition, KitRules, barrier_placed
from pursuit.strategy.kitsearch import Searcher, SearchResult
from pursuit.strategy.kitvalue import EvalWeights

KIT_EVADER_NAME = "kit_evader"
KIT_CHASER_NAME = "kit_chaser"

#: Deepening ceiling in plies; see the module docstring.
MAX_DEPTH = 14

#: Milliseconds per second, for the `max_decision_ms` leaf.
_MS = 1000.0


def rules_from(game_params: GameParams) -> KitRules:
    """The search ceilings from the loaded `game_params.json`."""
    return KitRules(board_size=game_params.board_size, max_steps=game_params.move_ceiling,
                    survival_threshold=game_params.survival_threshold)


def position_from(state: GameState, game_params: GameParams, to_move: str) -> KitPosition:
    """A `GameState` as the root of a kit search for the seat `to_move`."""
    return KitPosition(
        thief=tuple(state.thief), cop=tuple(state.cop), barriers=frozenset(state.barriers),
        barriers_left=max(0, game_params.barrier_quota - state.barriers_placed),
        step=max(0, state.turn - 1), to_move=to_move)


class _KitSearchBrain(BrainBase):
    """What the two seats share: construction, the budget, and the search call."""

    seat: str = THIEF

    def __init__(self, role: str, params=None, game_params: GameParams = None, *,
                 weights: EvalWeights | None = None, rng: random.Random | None = None,
                 budget_ms: float | None = None, max_depth: int = MAX_DEPTH) -> None:
        """`params` is the registry's `StrategyParams`; its `max_decision_ms` is the budget
        unless `budget_ms` overrides it (training does). Raises ValueError when `role` is not
        this brain's seat, or when no budget is available from either source."""
        if role != self.seat:
            raise ValueError(f"{type(self).__name__} plays {self.seat!r}, not {role!r}")
        if game_params is None:
            raise ValueError(f"{type(self).__name__} needs game_params for the board ceilings")
        configured = getattr(params, "max_decision_ms", None) if params is not None else None
        budget = budget_ms if budget_ms is not None else configured
        if budget is None or budget <= 0:
            raise ValueError(f"{type(self).__name__}: a positive decision budget is required "
                             f"(strategy.json max_decision_ms, or budget_ms)")
        self.role = role
        self.game_params = game_params
        self.rules = rules_from(game_params)
        self.budget_seconds = float(budget) / _MS
        self.max_depth = max_depth
        self.searcher = Searcher(self.rules, weights=weights, rng=rng)
        self.last_result: SearchResult | None = None

    def _pick_move(self, obs: Observation, state: GameState) -> Decision:
        return self._decide_move(obs, state)

    def _search(self, state: GameState) -> SearchResult:
        root = position_from(state, self.game_params, self.seat)
        self.last_result = self.searcher.search(
            root, budget_seconds=self.budget_seconds, max_depth=self.max_depth)
        return self.last_result

    def seed(self, value: int) -> None:
        """Reseed the tie-break stream for a new game, so a log can reproduce it."""
        self.searcher.rng = random.Random(value)


class KitEvader(_KitSearchBrain):
    """The thief: keep two cells from the cop, then keep the room the cop is trying to take."""

    seat = THIEF

    def _decide_move(self, obs: Observation, state: GameState) -> Decision:
        """The thief never places a barrier (STRAT-05): the chosen child's thief cell."""
        result = self._search(state)
        return Decision(move=result.choice.thief, source=MoveSource.SEARCH, barrier=None)


class KitChaser(_KitSearchBrain):
    """The cop: close in, and spend barriers where they take cycles and exits away."""

    seat = COP

    def _decide_move(self, obs: Observation, state: GameState) -> Decision:
        """A barrier child is reported as `move == own cell` plus the cell walled, which is
        the shape `kit/bridge_actions.to_wire` turns into `STAY` + `barrier_placed`."""
        result = self._search(state)
        root = position_from(state, self.game_params, COP)
        wall = barrier_placed(root, result.choice)
        if wall is not None:
            return Decision(move=tuple(state.cop), source=MoveSource.SEARCH, barrier=wall)
        return Decision(move=result.choice.cop, source=MoveSource.SEARCH, barrier=None)
