"""The leaves of `kit.json` whose validation is a paragraph, not a call.

Split out of `kit/config.py` at the Segal Table 5 150-code-line ceiling, on
the precedent `kit_config_fields.py` and `kit_config_read.py` already set for
this same loader: `config.py` keeps the SHAPE of the file (the frozen
`KitConfig`, the one `load_kit_config` that assembles it, the rule-38
refusal), and every leaf that needs more than a bare `require_*` is read
here. `read_typed` in `kit_config_read.py` covers the three blocks that ARE
dataclass-shaped (`terms`, `budgets`, `gateway`); these four are the ones
that are not.

Each function raises rather than repairing, and each message names the
offending key. A `kit.json` that is wrong on league day must stop the
process, not start it carrying a silently substituted value: the terms in
this file are SIGNED, so "close enough" is a failed audit rather than a
degraded game.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

from pursuit.kit.kit_config_fields import (
    GAME_PARAMS_FILE,
    KIT_CONFIG_FILE,
    KIT_CONFIG_SOURCE,
    SCENT_FILE,
    SECURITY_FILE,
    KitKey,
)
from pursuit.shared.loader_helpers import require_int, require_key, require_list
from pursuit.shared.roles import POLICE, THIEF

if TYPE_CHECKING:  # pragma: no cover - the annotation only, never a runtime import
    from pursuit.kit.config import KitConfig

#: Named so a reader can see the whole set `load_kit_config` opens at a
#: glance: kit.json itself, security.json for the group id, and the two
#: companions the signed terms are cross-checked against.
COMPANION_FILES = (KIT_CONFIG_FILE, SECURITY_FILE, GAME_PARAMS_FILE, SCENT_FILE)


def read_object(path: Path) -> dict:
    """The JSON object at *path*.

    Raises
    ------
    FileNotFoundError
        If *path* does not exist -- propagated unchanged, because a missing
        kit.json is a deployment fact and not something to paper over.
    json.JSONDecodeError
        If the file is not valid JSON.
    TypeError
        If the file parses to anything other than an object.
    """
    with path.open(encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise TypeError(f"{KIT_CONFIG_SOURCE} must be a JSON object")
    return data


def read_members(data: dict) -> tuple:
    """`members` as a tuple of names.

    Raises
    ------
    KeyError
        If `members` is absent. It ships EMPTY, not missing: an empty roster
        is a stated absence a human still has to fill, and defaulting it
        would put a nameless team in a declaration artifact.
    TypeError
        If `members` is not a list, or any entry is not a string.
    """
    members = require_list(data, KitKey.MEMBERS, source=KIT_CONFIG_SOURCE)
    for name in members:
        if not isinstance(name, str):
            raise TypeError(
                f"{KIT_CONFIG_SOURCE} '{KitKey.MEMBERS}' must hold strings, got {name!r}"
            )
    return tuple(members)


def read_declared(data: dict) -> int | None:
    """`num_games_declared`: present, and either null or a non-negative int.

    Null is ACCEPTED here and refused later by `require_declared_games` below
    -- loading the file and starting a league game are different moments, and
    a tool that only wants to read the terms must not be blocked by a leaf a
    human has yet to fill in.

    Raises
    ------
    KeyError
        If the key is absent entirely (which is not the same as null).
    ValueError
        If the value is neither null nor a non-negative int. Bools are
        refused explicitly: `True` is an `int` in Python and would otherwise
        become a declaration of one game played.
    """
    value = require_key(data, KitKey.NUM_GAMES_DECLARED, source=KIT_CONFIG_SOURCE)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(
            f"{KIT_CONFIG_SOURCE} '{KitKey.NUM_GAMES_DECLARED}' must be null or a "
            f"non-negative int, got {value!r}"
        )
    return value


def read_ports(data: dict) -> dict:
    """`internal_port` as `{"police": int, "thief": int}`.

    Exactly the two seats are read, so a third key is ignored and a missing
    one is a KeyError naming the role rather than a process that binds a
    port nobody expected.

    Raises
    ------
    KeyError
        If `internal_port` is absent, or holds neither role.
    TypeError
        If `internal_port` is not an object, or a port is not an int.
    """
    block = require_key(data, KitKey.INTERNAL_PORT, source=KIT_CONFIG_SOURCE)
    if not isinstance(block, dict):
        raise TypeError(f"{KIT_CONFIG_SOURCE} '{KitKey.INTERNAL_PORT}' must be a JSON object")
    return {role: require_int(block, role, source=KIT_CONFIG_SOURCE) for role in (POLICE, THIEF)}


#: The human procedure that supplies `num_games_declared`. Named in the refusal
#: so the message tells its reader what to do, not merely what went wrong.
RUNBOOK = "docs/phases/phase-9/KIT-LEAGUE-RUNBOOK.md"


def require_declared_games(cfg: KitConfig) -> int:
    """Return the rule-37 games-played declaration, or refuse to start.

    Raises
    ------
    ValueError
        If `num_games_declared` is null -- naming the runbook, because the only
        correct fix is a human entering the real number.
    """
    if cfg.num_games_declared is None:
        raise ValueError(
            f"{KIT_CONFIG_SOURCE} '{KitKey.NUM_GAMES_DECLARED}' is null, so kit mode "
            f"refuses to start. Rule 38 (docs/RULES.md:79) makes a false games-played "
            f"declaration an ABSOLUTE disqualification, so nothing here may default, "
            f"infer or guess it. A human enters the number by hand, following {RUNBOOK}."
        )
    return cfg.num_games_declared
