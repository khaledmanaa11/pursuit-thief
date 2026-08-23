"""Our strategy layer behind the kit's observation -- Regime A when the wire
gives the rival's cell away, Regime B when it does not.

The kit never puts the rival's cell on the wire AS A FIELD (fact sheet D Sec7:
"there is nothing for a brain to cheat with"), but in practice both cells are
public every turn: the cop's `capture_claim` names its own current cell, and
each side's transmitted smell grid peaks on the cell it stands on
(`bridge_physics.fresh_argmax`). `bridge_physics.rival_cell` reads whichever
applies to our seat; when it yields a cell the brain plays Regime A on it --
exactly, not sampled (`bridge_actions.run_brain`) -- and when it yields none
the bridge falls back to the adapter's own **Regime B**, `known_cell=None`,
fed the smell grid as a likelihood (`bridge_estimate`). Nothing is invented:
every cell read here arrived on the wire from the opponent itself.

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
from dataclasses import replace

from pursuit.kit.bridge_actions import run_brain, to_wire
from pursuit.kit.bridge_estimate import estimate, fold_smell
from pursuit.kit.bridge_physics import Coord, engine_role, rival_cell
from pursuit.network.brain_wiring import build_turn_collaborators, inner_brain
from pursuit.shared.inference import Inference
from pursuit.shared.state import GameState
from pursuit.strategy.beliefadapter import BeliefAdapter

#: The other seat's `GameState` field name, for the Regime-B placeholder.
_OPPONENT = {"cop": "thief", "thief": "cop"}


def kit_strategy(strategy):
    """`strategy` with the KIT's mover selected -- `kit_class`, not `brain_class`.

    The two protocols have different rules (reference-v3 is sequential and its
    positions are public; v1.00 is simultaneous), so each carries its own brain
    selector and this bridge plays the kit's one. Nothing else in the params
    changes, so the weights path, the leaf mode and the decision budget are the
    configured ones. Raises AttributeError naming the leaf when `kit_class` is
    absent -- a kit process with no kit mover must not silently play the v1.00
    one, which is the regression this split exists to prevent.
    """
    kit_class = getattr(strategy, "kit_class", None)
    if not kit_class:
        raise AttributeError(
            "strategy.json carries no 'kit_class': the league-kit wire needs its own "
            "mover (docs/PRD_kit_thief.md); the v1.00 'police_class'/'thief_class' "
            "selects a simultaneous-turn brain and is not it")
    return replace(strategy, brain_class=kit_class)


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
        self.brain, self.scent_field, self.language = build_turn_collaborators(
            cfg, strategy=kit_strategy(cfg.strategy))
        #: What a fresh emission reads after its one pre-transmission decay (Regime A).
        self.fresh = round(cfg.scent.source - cfg.scent.decay, 3)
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
        rival_claim: Coord | None = None,
    ) -> tuple[str, Coord | None]:
        """One half-turn: `(move_token, barrier_cell | None)`.

        Every argument is the kit engine's own observation, passed in rather
        than recomputed here -- this module owns no physics, so it cannot
        disagree with the engine about what was legal. `last_state` is left
        holding the state this call built, for `HintBridge.compose`.

        `rival_claim` is the cop's last `capture_claim`. When it -- or, for
        the cop seat, the thief's fresh smell argmax -- gives the rival's
        exact cell, the brain plays Regime A on it (`bridge_actions.run_brain`);
        otherwise the estimate below stands in and Regime B is played.
        """
        known = rival_cell(self.role, rival_claim, rival_smell, self.fresh)
        guess = known if known is not None else estimate(self.belief, rival_smell, own_cell)
        state = GameState(
            **{self.role: tuple(own_cell), _OPPONENT[self.role]: guess},
            barriers=frozenset(barriers),
            barriers_placed=barriers_placed,
            turn=step,
        )
        self.last_state = state
        fold_smell(self.belief, rival_smell, self.board_size, self.cfg.belief.scent_weight)
        decision = run_brain(
            self.brain, state=state, inference=inference, own_cell=tuple(own_cell),
            estimate=guess, step=step, barriers_placed=barriers_placed,
            scent_field=self.scent_field, rules=self.cfg.rules,
            rival_cell=known, opponent=_OPPONENT[self.role],
        )
        action = to_wire(
            decision, role=self.role, own_cell=tuple(own_cell),
            legal_tokens=legal_tokens, barrier_targets=barrier_targets,
        )
        self.fallbacks += action.fallbacks
        self.dropped_barriers += action.dropped_barriers
        return action.token, action.barrier
