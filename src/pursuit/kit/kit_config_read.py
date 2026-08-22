"""Validation helpers for kit.json: coordinates, typed blocks, and the
cross-check that keeps the kit terms equal to the numbers already in play.

WHY THE CROSS-CHECK EXISTS. `config/<role>/kit.json` restates board size,
starting cells, barrier quota, both ceilings and all three pheromone constants
-- numbers `game_params.json` and `scent.json` already carry, and that
`docs/PARAMETERS.md` marks fixed or minimum. A second copy is a second place to
drift, and a drifted copy is not a config bug: the wire terms are SIGNED, so a
seat that signs 7 and plays 8 fails its own opponent's audit. The loader
therefore refuses to build a `KitConfig` whose terms disagree with the shipped
files, and the error names the offending key rather than reporting a mismatch
in the abstract.

WHY IT IS ONLY THESE NINE. The comparison can only be made where BOTH files
hold the number. `min_center_intensity` and `num_games` are the kit's own and
have no v1.00 counterpart (they are cited to the kit's file and line in
kit.json's `_sources`); `setting` and `hint_max_words` live in `language.json`,
whose loader reaches into the LLM provider registry, so importing it here would
couple loading a config file to the language layer.
"""

from __future__ import annotations

from dataclasses import fields
from pathlib import Path
from typing import TypeVar

from pursuit.kit.kit_config_fields import (
    GAME_PARAMS_FILE,
    KIT_CONFIG_SOURCE,
    SCENT_FILE,
    KitTerms,
)
from pursuit.shared.config import load_game_params
from pursuit.shared.loader_helpers import require_float, require_int, require_key, require_str
from pursuit.shared.scent_config import load_scent_model

COORD_LENGTH = 2

#: Annotation TEXT -> validator. `from __future__ import annotations` turns
#: every annotation into a string, so the dispatch is by name, not by type.
_REQUIRE = {"int": require_int, "float": require_float, "str": require_str}

#: `KitTerms` field -> the `GameParams` attribute holding the same number.
GAME_PARAM_CHECKS = (
    ("board_size", "board_size"),
    ("max_steps", "move_ceiling"),
    ("survival_threshold", "survival_threshold"),
    ("barriers_max", "barrier_quota"),
    ("cop_start", "cop_start"),
    ("thief_start", "thief_start"),
)

#: `KitTerms` field -> the `ScentModel` attribute holding the same number.
SCENT_CHECKS = (
    ("emit_intensity", "source"),
    ("decay_per_step", "decay"),
    ("smell_grid_size", "window"),
)

T = TypeVar("T")


def require_coord(data: dict, key: str, *, source: str) -> tuple:
    """Return `data[key]` as a `(row, col)` tuple of ints.

    Raises
    ------
    KeyError
        If *key* is absent.
    TypeError
        If the value is not a two-element list of ints. Bools are refused
        explicitly: `True` is an `int` in Python and would pass silently.
    """
    value = require_key(data, key, source=source)
    if not isinstance(value, list) or len(value) != COORD_LENGTH:
        raise TypeError(
            f"{source} field '{key}' must be a [row, col] list of 2 ints, got {value!r}"
        )
    for item in value:
        if isinstance(item, bool) or not isinstance(item, int):
            raise TypeError(f"{source} field '{key}' must hold ints, got {item!r}")
    return (value[0], value[1])


def read_typed(cls: type[T], data: object, *, source: str, coords: tuple = ()) -> T:
    """Build frozen dataclass *cls* from *data*, one validator per declared field.

    The dataclass IS the schema: field names are the required JSON keys and the
    declared types choose the validator, so a block cannot gain a field without
    gaining a required key.

    Raises
    ------
    KeyError
        If a declared field has no key in *data*.
    TypeError
        If *data* is not an object, a value carries the wrong type, or a field
        is annotated with a type this reader has no validator for.
    """
    if not isinstance(data, dict):
        raise TypeError(f"{source} block for {cls.__name__} must be a JSON object")
    values: dict = {}
    for field in fields(cls):
        if field.name in coords:
            values[field.name] = require_coord(data, field.name, source=source)
            continue
        reader = _REQUIRE.get(field.type)
        if reader is None:
            raise TypeError(
                f"{cls.__name__}.{field.name} is annotated {field.type!r}, which "
                f"{__name__} has no validator for"
            )
        values[field.name] = reader(data, field.name, source=source)
    return cls(**values)


def cross_check_terms(terms: KitTerms, config_dir: Path | str) -> None:
    """Refuse *terms* that disagree with the shipped game_params.json/scent.json.

    Raises
    ------
    ValueError
        On the first disagreement, naming the kit key, the other file and both
        values.
    FileNotFoundError
        If either companion config file is missing from *config_dir*.
    """
    directory = Path(config_dir)
    params = load_game_params(directory / GAME_PARAMS_FILE)
    scent = load_scent_model(directory / SCENT_FILE)
    for pairs, other, filename in (
        (GAME_PARAM_CHECKS, params, GAME_PARAMS_FILE),
        (SCENT_CHECKS, scent, SCENT_FILE),
    ):
        for key, attr in pairs:
            mine, theirs = getattr(terms, key), getattr(other, attr)
            if mine != theirs:
                raise ValueError(
                    f"{KIT_CONFIG_SOURCE} 'terms.{key}' is {mine!r} but {filename} "
                    f"'{attr}' is {theirs!r}. The kit terms are SIGNED, so a seat that "
                    f"signs one number and plays another fails its opponent's audit; "
                    f"docs/PARAMETERS.md is the single source of numeric truth."
                )
