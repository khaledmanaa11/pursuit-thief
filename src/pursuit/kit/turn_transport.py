"""The `Transport` protocol and the OUTBOUND half of one kit half-turn.

Split from `turn.py` at the Segal Table 5 150-code-line ceiling. What collects here is
everything that happens between "it is our move" and "there is a `TurnMessage` to push":
building the fresh per-sub-game engine, driving the brain bridge, reading the hint and its
intent flag off the language bridge, and assembling the wire shape. None of it holds state --
the peer does -- so each piece is checkable without standing a whole sub-game up.

THE INTENT FLAG IS READ BY BUILDING THE SAME PLAN, NOT BY GUESSING. `HintBridge.compose`
builds a `DeceptionPlan` internally and returns only the sentence, but the sealed record must
carry the plan's `intent` (fact sheet D §2.3): a bluff sealed as `"truth"` is a lie about our
own good faith, sitting inside a commitment the opponent re-hashes at the audit. So
:func:`plan_intent` builds the plan first from the identical arguments, then REWINDS the
bridge's shared `rng` so the composer draws from the same stream position and therefore
reaches the identical plan. Same inputs, same stream -> same flag as the sentence actually
sent. Calling `plan_deception` twice without the rewind would seal the flag of a plan nobody
composed.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Protocol

from pursuit.kit.board import Board
from pursuit.kit.bridge_physics import Coord, engine_role
from pursuit.kit.config import KitConfig
from pursuit.kit.engine import SubGameEngine
from pursuit.kit.messages import TurnMessage
from pursuit.kit.outcome import Role
from pursuit.kit.scent import Trail, parse_smell_grid
from pursuit.strategy.belief import BeliefMap
from pursuit.strategy.deception import plan_deception

#: The other seat's engine name -- the role a fallback belief map TRACKS.
OPPONENT_SEAT = {"cop": "thief", "thief": "cop"}

#: The thief's survival claim, `{"type": "survival"}` (fact sheet D §3.7). A fresh copy is
#: handed out per turn so no message can mutate the one every later message would carry.
SURVIVAL_CLAIM = {"type": "survival"}


class Transport(Protocol):
    """The four wire calls a `SubGamePeer` makes. Pushes are awaited; polls never block.

    A polling read that could block would let two peers each wait inside the other's handler,
    which is the highest-severity failure this design has (see `kit/tools.py`).
    """

    async def send_turn(self, message: dict) -> None:
        """Push one half-turn to the opponent's `receive_turn`."""

    async def send_audit(self, payload: dict) -> None:
        """Push our end-of-game reveal to the opponent's `submit_audit`."""

    def poll_turn(self) -> dict | None:
        """The next queued inbound turn, or None when nothing has arrived yet."""

    def poll_audit(self) -> dict | None:
        """The opponent's reveal, or None while it has not arrived yet."""


def build_engine(cfg: KitConfig, role: Role | str) -> SubGameEngine:
    """A fresh half-engine and trail for one sub-game (rule 52: new engine, new trail).

    Raises ValueError for a role that is not a seat, or a start cell off the signed board.
    """
    terms = cfg.terms
    start = terms.cop_start if Role(role) is Role.POLICE else terms.thief_start
    return SubGameEngine(
        board=Board(terms.board_size), role=Role(role),
        position=(int(start[0]), int(start[1])),
        trail=Trail(cfg.scent_model, terms.board_size, field_size=terms.smell_grid_size,
                    emit_intensity=terms.emit_intensity, decay_per_step=terms.decay_per_step,
                    min_center_intensity=terms.min_center_intensity),
        max_steps=terms.max_steps, survival_threshold=terms.survival_threshold,
        barriers_max=terms.barriers_max)


def cop_barriers(engine: SubGameEngine) -> int:
    """How many barriers THE COP has placed, whichever seat we hold.

    `GameState.barriers_placed` is defined as the cop's running count
    (`shared/state.py:26-28`), and that is the quantity the arena measured the
    brains against (`training/kit_policies.py:125` passes
    `quota - barriers_left`). Our own `barriers_placed` answers it only in the
    police seat: `place_own_barrier` refuses for the thief, so a thief reading
    its own counter sees 0 for the whole game and searches as though the cop
    still held every barrier in the quota -- the "tested policy is not the
    played policy" divergence `bridge_actions` warns about. The engine already
    tracks the true figure as `opponent_barriers`.
    """
    return engine.barriers_placed if engine.role is Role.POLICE else engine.opponent_barriers


def choose_action(brain, engine: SubGameEngine, step: int,
                  inference) -> tuple[str, Coord | None, Coord]:
    """Decide and APPLY one own half-turn; return `(token, barrier | None, cell we stood on)`.

    Barrier FIRST, then the move (fact sheet D §2.3), so the `state` string sealed for this
    same step already lists the new barrier. Raises `IllegalMove` when the brain hands back
    something the kit physics forbid -- our own illegal move must die here, not at an audit.
    """
    stood = engine.position
    token, barrier = brain.decide(
        step=step, own_cell=stood, barriers=frozenset(engine.barriers),
        barriers_placed=cop_barriers(engine), legal_tokens=tuple(engine.legal_moves()),
        barrier_targets=tuple(engine.barrier_targets()),
        rival_smell=parse_smell_grid(engine.rival_scent), inference=inference,
        rival_claim=engine.rival_claim)
    if barrier is not None:
        engine.place_own_barrier(barrier)
    engine.apply_own_move(token)
    return token, barrier, stood


def deception_belief(brain, board_size: int, role: str) -> BeliefMap:
    """The brain's own belief map, or an untouched one when belief is disabled.

    Mirrors `network/turn_language.build_deception_plan`'s own fallback, so a raw brain still
    gets a planner rather than a crash. Raises ValueError for a role that is not a seat.
    """
    seat = engine_role(role)
    belief = getattr(brain, "belief", None)
    return belief if belief is not None else BeliefMap(board_size, OPPONENT_SEAT[seat])


def plan_intent(hints, *, role: str, destination, state, params, belief, scent, weights,
                own_cell=None) -> str:
    """The truthfulness flag of the plan `hints.compose` is ABOUT to build.

    See the module docstring for the rewind. `own_cell` is accepted and discarded so one
    keyword set drives both this call and the composer's: the claim is about where we LAND.
    Raises TypeError when *hints* carries no `rng` -- without the shared stream the flag
    could not be the composed sentence's, and a fabricated one is worse than none.
    """
    del own_cell
    rng = getattr(hints, "rng", None)
    if rng is None:
        raise TypeError("plan_intent needs the hint bridge's own `rng`: the intent flag is "
                        "read by rebuilding the plan the composer draws from that stream")
    seat = engine_role(role)
    saved = rng.getstate()
    try:
        plan = plan_deception(seat, replace(state, **{seat: tuple(destination)}), params,
                              belief, rng, hints.language.deception_config,
                              scent=scent, weights=weights)
    finally:
        rng.setstate(saved)
    return plan.intent.value


async def compose_hint(hints, brain, *, role: str, own_cell, destination, params,
                       board_size: int) -> tuple[str, str]:
    """This half-turn's `(hint text, intent flag)`, from the two bridges alone."""
    shared = {"role": role, "own_cell": tuple(own_cell), "destination": tuple(destination),
              "state": brain.last_state, "params": params,
              "belief": deception_belief(brain, board_size, role),
              "scent": brain.scent_field, "weights": brain.weights}
    intent = plan_intent(hints, **shared)
    return await hints.compose(**shared), intent


def turn_message(*, step: int, role: Role | str, commit: str, hint: str, smell_grid: dict,
                 timestamp: str, barrier=None, claim=None, answer=None,
                 survived: bool = False) -> TurnMessage:
    """Assemble the ten-key outbound turn. Raises ValueError for a role that is not a seat."""
    return TurnMessage(
        step=step, sender=Role(role).value, commit=commit, hint=hint, timestamp=timestamp,
        smell_grid=smell_grid,
        barrier_placed=([int(barrier[0]), int(barrier[1])] if barrier is not None else None),
        capture_claim=claim, claim_response=answer,
        win_claim=(dict(SURVIVAL_CLAIM) if survived else None))
