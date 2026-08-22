"""The language half of a kit half-turn: decode one hint, compose the next.

Both directions already exist in this tree behind `services/language_turn.py`,
which is timeout-guarded in ONE place (D-33). This bridge adds exactly what
the kit's wire adds and nothing else:

1. **The signed word cap**, which is not necessarily `language.json`'s own
   `hint_word_limit` that `compose_outgoing` already enforces.
2. **No digits survive (rule 27)**, which is stricter than the coordinate-PAIR
   guard our own protocol needs.

Both are `hint_bridge_text.legalise`'s, split out at the 150-code-line ceiling
and re-exported here; that module's docstring carries the reasoning. What is
left in THIS file is the async half: the two guarded provider calls and the
per-turn state they need.

The intent flag is `strategy/deception.plan_deception`'s, decided from the
board AFTER the move and before any text exists (rule 25 / LANG-03): this
module never chooses what to claim, and the kit seals the flag into the
record, so a bluff recorded as truth would be tampering (fact sheet D Sec7).
"""

from __future__ import annotations

import logging
import random
from dataclasses import replace

from pursuit.kit.bridge_physics import Coord, engine_role
from pursuit.kit.hint_bridge_text import legalise, strip_digits
from pursuit.services.language_turn import (
    compose_outgoing,
    decode_incoming,
    turn_budget_seconds,
)
from pursuit.shared.inference import NO_EVIDENCE, Inference
from pursuit.shared.state import GameState
from pursuit.strategy.deception import plan_deception

_log = logging.getLogger(__name__)

#: `token_usage()`'s keys -- structural names, not values.
USAGE_KEYS = ("calls", "input_tokens", "output_tokens", "level", "available")

_ZERO_USAGE = {"calls": 0, "input_tokens": 0, "output_tokens": 0, "level": None,
               "available": False}

#: `strip_digits` is re-exported, not re-implemented: it was public here
#: before the split and every caller keeps its import path.
__all__ = ("USAGE_KEYS", "HintBridge", "legalise", "strip_digits")


class HintBridge:
    """Decode and compose for one seat, one sub-game.

    `language_runtime` is `network/language_wiring.build_language_runtime`'s
    output (the same object `BrainBridge` holds as `.language`), `net` the
    loaded `NetworkParams` whose two bounds set the per-call timeout, and
    `rng` the deception stream. The injected `rng` is used in preference to
    `language_runtime.deception_rng` so a kit series can seed its claims
    reproducibly from its own sub-game number without reaching inside the
    runtime.
    """

    def __init__(self, language_runtime, net, rng: random.Random, hint_max_words: int) -> None:
        """Raises ValueError on a non-positive `hint_max_words` -- the cap is
        a signed term and there is no sane default to fall back to.

        Bools are refused explicitly, matching `legalise`'s own check and the
        loader convention (`kit_config_read.require_coord`): `True` is an
        `int` in Python, `require_int` does not screen it out, and it would
        arrive here as a silent one-word cap."""
        whole = isinstance(hint_max_words, int) and not isinstance(hint_max_words, bool)
        if not whole or hint_max_words <= 0:
            raise ValueError(
                f"HintBridge: hint_max_words must be a positive int, got {hint_max_words!r}"
            )
        self.language = language_runtime
        self.net = net
        self.rng = rng
        self.hint_max_words = hint_max_words

    async def decode(self, text: str, step: int) -> Inference:
        """One inbound hint as an `Inference`; `NO_EVIDENCE` for empty text.

        Never raises and never returns a partial reading -- `decode_incoming`
        already owns that contract, including the provider timeout.
        """
        if not text or not text.strip():
            _log.debug("HintBridge: step %d carried no hint text", step)
            return NO_EVIDENCE
        return await decode_incoming(
            text, self.language.decode_context, timeout=turn_budget_seconds(self.net)
        )

    async def compose(
        self,
        *,
        role: str,
        own_cell: Coord,
        destination: Coord,
        state: GameState,
        params,
        belief,
        scent=None,
        weights=None,
    ) -> str:
        """This half-turn's outgoing hint, capped and digit-free.

        `state` is the PRE-turn state and `destination` the cell just chosen;
        the claim is built against `state` with our own seat moved to
        `destination`, mirroring `network/turn_language.build_deception_plan`
        -- "a lie that contradicts our own action is not deception, it is
        noise". `own_cell` is the caller's own record of where we stood, and
        is cross-checked against `state`: a bridge caller holding a stale
        state would otherwise compose a claim about the wrong cell and seal
        it, and a desync is far easier to fix than to detect at an audit.
        Raises ValueError on that mismatch.
        """
        seat = engine_role(role)
        stood = state.cop if seat == "cop" else state.thief
        if tuple(stood) != tuple(own_cell):
            raise ValueError(
                f"HintBridge.compose: own_cell {tuple(own_cell)} disagrees with the "
                f"{seat} cell {tuple(stood)} in the supplied state"
            )
        claim_state = replace(state, **{seat: tuple(destination)})
        plan = plan_deception(
            seat, claim_state, params, belief, self.rng,
            self.language.deception_config, scent=scent, weights=weights,
        )
        context = self._bluff_context()
        text = await compose_outgoing(plan, context, timeout=turn_budget_seconds(self.net))
        return legalise(text, plan, context, hint_max_words=self.hint_max_words)

    def token_usage(self) -> dict:
        """`{calls, input_tokens, output_tokens, level, available}` from the
        gatekeeper's own `TokenBudget` (`services/llm/budget.py`), which is
        where every provider call is already settled.

        `available` is False with zeros everywhere when the gatekeeper carries
        no budget at all (D-68's mail instance shape) -- an honest "not
        measured", never a fabricated total.
        """
        budget = getattr(self.language.gatekeeper, "budget", None)
        if budget is None:
            return dict(_ZERO_USAGE)
        report = budget.report()
        usage = {key: report.get(key) for key in USAGE_KEYS if key != "available"}
        usage["available"] = True
        return usage

    def _bluff_context(self):
        """The runtime's `BluffContext` with the CURRENT degrade level --
        04-10 carry-over K: the stored field goes stale mid-game, so it is
        refreshed from `gatekeeper.budget.level` before every call."""
        context = self.language.bluff_context
        budget = getattr(self.language.gatekeeper, "budget", None)
        if budget is None:
            return context
        return replace(context, degrade_level=budget.level)
