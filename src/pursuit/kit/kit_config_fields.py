"""Key names and the three typed sub-blocks of `config/<role>/kit.json`.

Split from `kit/config.py` at the Segal Table 5 150-code-line ceiling, on the
exact precedent `shared/league_config_fields.py` set for
`shared/league_config.py`: the loader keeps the reading, the field module keeps
the vocabulary, and `config.py` re-exports everything so callers have ONE
import path.

`TERMS_KEYS` is copied verbatim from the league kit (`sparring/config.py:48-50`)
and is the CLOSED set of 14 the pair signs. `survival_threshold` is on
`KitTerms` because the engine needs it and the App. F binding table carries it,
but it is NOT in `TERMS_KEYS` and therefore never enters a terms signature --
`min_center_intensity` is the mirror image, signed but absent from the binding
table. Adding a key here without adding it there (or the reverse) silently
changes what gets hashed, so both sets are stated once and only once.
"""

from __future__ import annotations

from dataclasses import dataclass

from pursuit.shared.roles import POLICE, THIEF

KIT_CONFIG_SOURCE = "kit.json"
KIT_CONFIG_FILE = "kit.json"
GAME_PARAMS_FILE = "game_params.json"
SCENT_FILE = "scent.json"
SECURITY_FILE = "security.json"

#: The 14 signed keys, in the kit's own declaration order. Canonical JSON sorts
#: them again before hashing, so this order is for humans; the MEMBERSHIP is
#: what the signature depends on.
TERMS_KEYS = (
    "board_size", "smell_grid_size", "decay_per_step", "emit_intensity",
    "min_center_intensity", "max_steps", "barriers_max", "setting", "hint_max_words",
    "axis_origin_corner", "axis_start_index", "thief_start", "cop_start", "num_games",
)

#: The five fields the kit's own `deadlines.Budgets` declares. `KitBudgets`
#: carries two more (audit and negotiation waits) that the kit derives from
#: `turn_timeout` instead of storing, so this tuple is what may be handed to a
#: `Budgets`-shaped constructor without an unexpected-keyword failure.
DEADLINE_FIELDS = (
    "turn_timeout", "watchdog_timeout", "poll_interval",
    "connect_timeout", "inbound_buffer_limit",
)

#: The two `KitTerms` fields that arrive as `[row, col]` JSON arrays.
COORD_KEYS = ("thief_start", "cop_start")


class KitKey:
    """Top-level field names in kit.json. Structural strings only -- no numeric
    value appears here (the QUAL-11 convention `ConfigKey` set)."""

    VERSION = "version"
    PROTOCOL = "protocol"
    GROUP_NAME = "group_name"
    MEMBERS = "members"
    WIRE_SHAPE = "wire_shape"
    SCENT_MODEL = "scent_model"
    INFO_MODE = "info_mode"
    NUM_GAMES_DECLARED = "num_games_declared"
    TERMS = "terms"
    BUDGETS = "budgets"
    GATEWAY = "gateway"
    INTERNAL_PORT = "internal_port"
    ARTIFACT_DIR = "artifact_dir"


@dataclass(frozen=True)
class KitTerms:
    """The negotiated game parameters, typed. Built only by `load_kit_config`.

    Field names are the JSON key names: `read_typed` drives its validation off
    them, so a renamed field renames the required key in one edit.
    """

    board_size: int
    smell_grid_size: int
    decay_per_step: float
    emit_intensity: float
    min_center_intensity: float
    max_steps: int
    survival_threshold: int
    barriers_max: int
    setting: str
    hint_max_words: int
    axis_origin_corner: str
    axis_start_index: int
    thief_start: tuple
    cop_start: tuple
    num_games: int

    def terms_dict(self) -> dict:
        """The 14 signed keys in `TERMS_KEYS` order, coordinates as JSON lists.

        `survival_threshold` is deliberately ABSENT -- see the module docstring.
        Coordinates are `list(...)`, not tuples: a serialiser that renders a
        tuple as `"(3, 3)"` produces a different canonical string and therefore
        a different signature from the same numbers.
        """
        signed = {
            "board_size": self.board_size,
            "smell_grid_size": self.smell_grid_size,
            "decay_per_step": self.decay_per_step,
            "emit_intensity": self.emit_intensity,
            "min_center_intensity": self.min_center_intensity,
            "max_steps": self.max_steps,
            "barriers_max": self.barriers_max,
            "setting": self.setting,
            "hint_max_words": self.hint_max_words,
            "axis_origin_corner": self.axis_origin_corner,
            "axis_start_index": self.axis_start_index,
            "thief_start": list(self.thief_start),
            "cop_start": list(self.cop_start),
            "num_games": self.num_games,
        }
        return {key: signed[key] for key in TERMS_KEYS}


@dataclass(frozen=True)
class KitBudgets:
    """How long THIS peer waits before classifying a silent opponent by rule.

    Never a game parameter and never a claim about the opponent (kit
    LEAGUE-OPS section 5: the budgets are yours).
    """

    turn_timeout: float
    watchdog_timeout: float
    poll_interval: float
    connect_timeout: float
    inbound_buffer_limit: int
    audit_wait: float
    negotiation_wait: float

    def deadline_fields(self) -> dict:
        """Just the five fields the kit's `Budgets` declares, ready to splat."""
        return {name: getattr(self, name) for name in DEADLINE_FIELDS}


@dataclass(frozen=True)
class KitGateway:
    """The one public port plus the two loopback role processes behind it."""

    public_port: int
    police_url: str
    thief_url: str

    def url_for(self, role: str) -> str:
        """Internal URL of the process that plays *role*.

        Raises
        ------
        ValueError
            If *role* is neither "police" nor "thief".
        """
        if role == POLICE:
            return self.police_url
        if role == THIEF:
            return self.thief_url
        raise ValueError(f"unknown role {role!r}; expected {POLICE!r} or {THIEF!r}")
