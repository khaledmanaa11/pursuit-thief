"""Our strategy layer behind the kit's hidden-position observation.

The kit never puts the rival's cell on the wire (fact sheet D Sec7: "there is
nothing for a brain to cheat with"). Our `BeliefAdapter` already has a name
for that -- **Regime B**, `known_cell=None` -- so this bridge invents no mode:
it pins the adapter to the one it already owns and feeds it the single piece
of rival evidence the kit does transmit, the smell grid.

WHAT THE OPPONENT'S SEAT HOLDS IN THE `GameState` WE BUILD. `GameState`
requires both cells and under `reference-v3` we have exactly one of them. The
other carries OUR OWN ESTIMATE -- the belief argmax, or the hottest smelled
cell when no belief map exists -- never a truth, because no truth ever
arrives. `BeliefAdapter.decide` overwrites that field with a cell sampled from
the posterior before the brain sees the state, and `belief_motion.spread`
re-substitutes its own hypothesis per cell, so the placeholder is read by
nothing that scores a move. Rules 2 and 9 are structural here rather than
promised: there is no channel to leak through.

THE SMELL GRID IS FOLDED AS A LIKELIHOOD, BEFORE `decide()`. Contracts Sec5
pins the inbound grid to REPLACE the rival field wholesale, so it is evidence
about where the rival stood when it emitted -- evidence about the PRE-
prediction posterior. Folding it before `decide()` lets the adapter's own
`predict()` carry it forward one joint turn, which is what a one-turn-ahead
map is for. The weighting is `belief_scent.scent_likelihood`'s verbatim: a
neutral 1.0 grid with `belief.json`'s `scent_likelihood.weight` times the
normalised intensity added on top (`bridge_physics.smell_likelihood`), so the
two readings reach `BeliefMap.update` on one scale. No cell is ever zeroed and
an empty grid is an exact no-op.
"""

from __future__ import annotations

import random

from pursuit.kit.bridge_actions import run_brain, to_wire
from pursuit.kit.bridge_physics import Coord, engine_role, hottest, smell_likelihood
from pursuit.network.brain_wiring import build_turn_collaborators, inner_brain
from pursuit.shared.inference import Inference
from pursuit.shared.state import GameState
from pursuit.strategy.beliefadapter import BeliefAdapter

#: The other seat's `GameState` field name, for the Regime-B placeholder.
_OPPONENT = {"cop": "thief", "thief": "cop"}


class BrainBridge:
    """One seat's mover, driven by the kit's observation instead of ours.

    Built from `network/brain_wiring.build_turn_collaborators(cfg)` -- the
    SAME call every live game already makes -- so the kit path plays the
    configured brain, belief map and scent field rather than a second copy of
    them. One instance per sub-game: everything it wraps is per-game state
    (rule 52) and is never shared across processes (rule 2).
    """

    def __init__(self, cfg, role: str, board_size: int, rng: random.Random) -> None:
        """Wire the collaborators for `role` ("police"/"cop", or "thief").

        Raises ValueError when `role` is neither seat, or when `board_size`
        disagrees with the loaded `game_params.json`: the kit's signed
        `terms.board_size` and ours must be one number, and a silent
        disagreement would have every legality check answering for a
        different board from the one being played.
        """
        self.role = engine_role(role)
        if board_size != cfg.params.board_size:
            raise ValueError(
                f"BrainBridge: kit board_size {board_size} != game_params.json "
                f"board_size {cfg.params.board_size}"
            )
        self.cfg = cfg
        self.board_size = board_size
        self.rng = rng
        self.brain, self.scent_field, self.language = build_turn_collaborators(cfg)
        self.fallbacks = 0
        self.dropped_barriers = 0
        self.last_state: GameState | None = None

    @property
    def adapter(self) -> BeliefAdapter | None:
        """The `BeliefAdapter`, or None when `belief.enabled` is false."""
        return self.brain if isinstance(self.brain, BeliefAdapter) else None

    @property
    def belief(self):
        """The live `BeliefMap`, or None on a raw (unwrapped) brain."""
        return None if self.adapter is None else self.adapter.belief

    @property
    def weights(self):
        """The wrapped brain's evaluation vector, for the cop's herding claim
        (`network/turn_language.build_deception_plan` reads the same seam)."""
        return getattr(inner_brain(self.brain), "weights", None)

    def decide(
        self,
        *,
        step: int,
        own_cell: Coord,
        barriers: frozenset,
        barriers_placed: int,
        legal_tokens: tuple[str, ...],
        barrier_targets: tuple[Coord, ...],
        rival_smell: dict[Coord, float],
        inference: Inference | None,
    ) -> tuple[str, Coord | None]:
        """One half-turn: `(move_token, barrier_cell | None)`.

        Every argument is the kit engine's own observation, passed in rather
        than recomputed here -- this module owns no physics, so it cannot
        disagree with the engine about what was legal. `last_state` is left
        holding the state this call built, for `HintBridge.compose`.
        """
        estimate = self._estimate(rival_smell, own_cell)
        state = GameState(
            **{self.role: tuple(own_cell), _OPPONENT[self.role]: estimate},
            barriers=frozenset(barriers),
            barriers_placed=barriers_placed,
            turn=step,
        )
        self.last_state = state
        self._fold_smell(rival_smell)
        decision = run_brain(
            self.brain, state=state, inference=inference, own_cell=tuple(own_cell),
            estimate=estimate, step=step, barriers_placed=barriers_placed,
            scent_field=self.scent_field, rules=self.cfg.rules,
        )
        action = to_wire(
            decision, role=self.role, own_cell=tuple(own_cell),
            legal_tokens=legal_tokens, barrier_targets=barrier_targets,
        )
        self.fallbacks += action.fallbacks
        self.dropped_barriers += action.dropped_barriers
        return action.token, action.barrier

    def _estimate(self, rival_smell: dict[Coord, float], own_cell: Coord) -> Coord:
        """Our own best guess at the rival's cell -- see the module docstring
        for why this is never truth and is read by nothing that scores a move.

        Belief argmax first; else the hottest smelled cell; else our own cell,
        the one cell we are certain is on the board and not a barrier.
        """
        belief = self.belief
        if belief is not None:
            return belief.argmax()
        return hottest(rival_smell) or tuple(own_cell)

    def _fold_smell(self, rival_smell: dict[Coord, float]) -> None:
        """Multiply the rival smell grid into the belief map as a likelihood.

        A raw brain has no map to fold into and is skipped; an empty grid is
        an exact no-op by `smell_likelihood`'s own construction.
        """
        belief = self.belief
        if belief is None or not rival_smell:
            return
        belief.update(
            smell_likelihood(rival_smell, self.board_size, self.cfg.belief.scent_weight)
        )
