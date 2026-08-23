"""Stand-ins for everything the two bridge modules talk to.

Not a `test_*.py` module (the `league_config_fixtures.py` precedent), so
pytest never collects it and `test_brain_bridge.py`, `test_bridge_actions.py`
and `test_hint_bridge.py` share one set.

NO REAL BRAIN, NO REAL PROVIDER, NO CONFIG TREE. `build_turn_collaborators`
is monkeypatched out in the bridge tests, so nothing here loads
`config/<role>/`, opens a socket, or reaches an LLM. `FakeAdapter` DOES
subclass the real `BeliefAdapter` -- `bridge_actions.run_brain` dispatches on
`isinstance`, so a duck-typed double would silently take the raw-brain path
and the Regime-B assertion would prove nothing -- but it overrides `decide`
and never runs the real Figure-7 pipeline.
"""

from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace

from pursuit.constants import MoveSource
from pursuit.shared.strategy_config import StrategyParams
from pursuit.strategy.base import Decision
from pursuit.strategy.belief import BeliefMap
from pursuit.strategy.beliefadapter import BeliefAdapter

BOARD_SIZE = 7
SCENT_WEIGHT = 4.0
#: The kit mover `brain_bridge.kit_strategy` selects; any registered name works here.
KIT_CLASS = "kit_evader"
#: docs/PARAMETERS.md Table 16: source 0.9, decay 0.10 -- so a fresh emission reads 0.8.
SCENT_SOURCE = 0.9
SCENT_DECAY = 0.1


def decision(move, barrier=None) -> Decision:
    """A `Decision` with a truthful provenance, for a fake that has none."""
    return Decision(move=move, source=MoveSource.HEURISTIC, barrier=barrier)


class FakeAdapter(BeliefAdapter):
    """A `BeliefAdapter` that records the call and returns a canned Decision.

    `__init__` deliberately does NOT call `super().__init__`: the real one
    builds a brain, a `Reliability` and a `DisplayBelief` from a full config,
    none of which the bridge reads.
    """

    def __init__(self, result: Decision, board_size: int = BOARD_SIZE) -> None:
        self.result = result
        self.belief = BeliefMap(board_size, "thief")
        self.brain = FakeRawBrain(result)
        self.calls: list[dict] = []

    def decide(self, state, inference, opponent_field, rules, *, known_cell=None):
        self.calls.append(
            {
                "state": state,
                "inference": inference,
                "field": opponent_field,
                "rules": rules,
                "known_cell": known_cell,
            }
        )
        return self.result


class FakeRawBrain:
    """An unwrapped brain: `_decide_move(obs, state)` is its only seam."""

    def __init__(self, result: Decision) -> None:
        self.result = result
        self.calls: list[tuple] = []
        self.weights = (1.0, 2.0)

    def _decide_move(self, obs, state) -> Decision:
        self.calls.append((obs, state))
        return self.result


@dataclass
class FakeBank:
    """`BluffContext.hint_bank`: one banked line, whatever the plan."""

    line: str = "The docks are quiet tonight."

    def select(self, plan, *, arena: str) -> str:
        self.selected = (plan, arena)
        return self.line


@dataclass
class FakeBudget:
    """`gatekeeper.budget`: the `TokenBudget` seam `token_usage` reads."""

    level: str = "full"
    calls: int = 3
    input_tokens: int = 120
    output_tokens: int = 45

    def report(self) -> dict:
        return {
            "calls": self.calls,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "level": self.level,
            "extra": "ignored",
        }


def fake_language(*, budget: FakeBudget | None = None, arena: str = "New York"):
    """A `LanguageRuntime`-shaped object: the four attributes the bridge reads."""
    bank = FakeBank()
    return SimpleNamespace(
        decode_context=SimpleNamespace(arena=arena),
        bluff_context=_BluffContext(hint_bank=bank, arena=arena, degrade_level="stale"),
        gatekeeper=SimpleNamespace(budget=budget),
        deception_config=SimpleNamespace(),
        deception_rng=None,
    )


@dataclass(frozen=True)
class _BluffContext:
    """Frozen, because `HintBridge._bluff_context` refreshes it with
    `dataclasses.replace` -- which a `SimpleNamespace` does not support."""

    hint_bank: FakeBank
    arena: str
    degrade_level: str


def fake_cfg(board_size: int = BOARD_SIZE, scent_weight: float = SCENT_WEIGHT,
             kit_class: str = KIT_CLASS):
    """An `AgentConfig`-shaped object: the five attributes `BrainBridge` reads.

    `strategy` is a real `StrategyParams` rather than a namespace because the
    bridge selects the KIT's mover with `dataclasses.replace`
    (`brain_bridge.kit_strategy`), which a `SimpleNamespace` does not support.
    """
    return SimpleNamespace(
        params=SimpleNamespace(board_size=board_size),
        belief=SimpleNamespace(scent_weight=scent_weight),
        rules=SimpleNamespace(name="fake-rules"),
        scent=SimpleNamespace(source=SCENT_SOURCE, decay=SCENT_DECAY),
        strategy=StrategyParams(
            brain_class="value_search", kit_class=kit_class, weights_path="",
            epsilon_eval=0.0, max_decision_ms=50, leaf_mode="stock", relax_turn=0),
    )
