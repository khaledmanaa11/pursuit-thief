"""StrategyParams + the field/key/validator schema table for strategy.json.

Run-2 architecture (docs/PRD_matrix_mover.md): the live decision path reads
exactly three tunables -- `weights_path` (the trained 15-weight artefact,
falls back to the hand-set prior when unset), `epsilon_eval` (off-policy
exploration; must be 0.0 in a league game) and `max_decision_ms` (the
per-turn budget). Every Q-learner-only key that lived here for run 1
(`alpha`, `gamma`, `qtable_path`, `sparring_mix`, `search_depth_cap`, ...)
is gone -- the matrix-game mover has no training-time hyperparameter that
the LIVE loader still needs to validate. training/ owns its own tunables
directly as module constants (see training/run_selfplay.py,
training/run_evolve.py), never through this config surface.

Every field here is an engineering default unless the field's own PRD entry
says otherwise (project rule 1) -- none is claimed as a docs/PARAMETERS.md
value.

TWO BRAIN SELECTORS, ONE PER PROTOCOL, AND THAT IS NOT DUPLICATION.
`brain_class` (from this role's `police_class`/`thief_class`) selects the mover
for the **v1.00** protocol, whose turn is SIMULTANEOUS; `kit_class` selects the
one for the league kit's `reference-v3` wire, whose turn is SEQUENTIAL and whose
positions are public in practice (docs/PRD_kit_thief.md Sec1). The two rule sets
need different movers, so one leaf cannot answer for both -- pointing the single
leaf at the kit brains regressed eight v1.00 integration tests, which is how this
split was found rather than guessed.

`max_decision_ms` is read ONLY by the kit search brains (`strategy/kitbrains.py`);
the v1.00 mover carries no per-turn clock. It is left in the one `[strategy]`
group rather than moved, because a second timing group for one consumer would be
the real duplication.
"""

from dataclasses import dataclass

from pursuit.config_keys import StrategyKey
from pursuit.shared.loader_helpers import require_float, require_int, require_str

STRATEGY_GROUP = "strategy"


@dataclass(frozen=True)
class StrategyParams:
    """Immutable container for every field the live decision path reads."""

    brain_class: str
    kit_class: str
    weights_path: str
    epsilon_eval: float
    max_decision_ms: int
    leaf_mode: str
    relax_turn: int


# (field_name, key, requirer, is_unit_interval [0, 1] range check)
SCHEMA = [
    ("kit_class", StrategyKey.KIT_CLASS, require_str, False),
    ("weights_path", StrategyKey.WEIGHTS_PATH, require_str, False),
    ("epsilon_eval", StrategyKey.EPSILON_EVAL, require_float, True),
    ("max_decision_ms", StrategyKey.MAX_DECISION_MS, require_int, False),
    ("leaf_mode", StrategyKey.LEAF_MODE, require_str, False),
    ("relax_turn", StrategyKey.RELAX_TURN, require_int, False),
]

#: The only leaf modes ValueSearchBrain implements; the loader rejects the rest.
LEAF_MODES = frozenset({"stock", "adaptive", "cautious"})
