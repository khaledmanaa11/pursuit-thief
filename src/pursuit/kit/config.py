"""Fail-loud loader for `config/<role>/kit.json` -- the league-kit (reference-v3)
protocol block, byte-identical under `config/police/` and `config/thief/` (D-77).

Follows `shared/league_config.py`'s convention: key names beside a frozen params
dataclass, `loader_helpers.require_*` for every leaf, and KeyError/TypeError/
ValueError that name the offending key. NO leaf has a default. Keys beginning
with `_` are documentation (`_sources`) and are simply never read.

TWO VALUES ARE DELIBERATELY NOT LEAVES OF THIS FILE.

`group_id` is `security.json`'s `team_code` (rule 45). Copying it into kit.json
would create a second place a team code could be changed, and the two would
disagree exactly once -- on league day, inside a signed greeting.

`num_games_declared` IS a leaf but ships as `null`, and `require_declared_games`
refuses to start kit mode while it stays null. This is the rule-38 games-played
declaration (`docs/RULES.md:79`), where a false number is an ABSOLUTE
disqualification. Nothing here defaults, infers or derives it -- not from
`terms.num_games` (which is how many sub-games a series HAS, not how many this
team has played), not from `games_played.json`, not from the artifact directory.
A human enters it, following `docs/phases/phase-9/KIT-LEAGUE-RUNBOOK.md`.

Three siblings carry the parts this file has no room for and re-exports so
callers keep ONE import path: `kit_config_fields` (key names and the typed
sub-blocks), `kit_config_read` (validators and the terms cross-check), and
`kit_config_blocks` (the leaves needing more than a `require_*`, plus the
rule-38 refusal `require_declared_games`).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pursuit.kit.kit_config_blocks import (
    RUNBOOK,
    read_declared,
    read_members,
    read_object,
    read_ports,
    require_declared_games,
)
from pursuit.kit.kit_config_fields import (
    COORD_KEYS,
    DEADLINE_FIELDS,
    KIT_CONFIG_FILE,
    KIT_CONFIG_SOURCE,
    SECURITY_FILE,
    TERMS_KEYS,
    KitBudgets,
    KitGateway,
    KitKey,
    KitTerms,
)
from pursuit.kit.kit_config_read import cross_check_terms, read_typed, require_coord
from pursuit.shared.loader_helpers import require_key, require_str
from pursuit.shared.roles import POLICE, THIEF
from pursuit.shared.security_config import load_security_config

__all__ = (
    "COORD_KEYS",
    "DEADLINE_FIELDS",
    "KIT_CONFIG_FILE",
    "KIT_CONFIG_SOURCE",
    "RUNBOOK",
    "TERMS_KEYS",
    "KitBudgets",
    "KitConfig",
    "KitGateway",
    "KitKey",
    "KitTerms",
    "cross_check_terms",
    "load_kit_config",
    "read_typed",
    "require_coord",
    "require_declared_games",
)


@dataclass(frozen=True)
class KitConfig:
    """Everything a kit-mode process needs from disk. Immutable, and built
    fresh per process: the two seats never share an object (CLAUDE.md rule 2)."""

    version: str
    protocol: str
    group_id: str
    group_name: str
    members: tuple
    wire_shape: str
    scent_model: str
    info_mode: str
    num_games_declared: int | None
    terms: KitTerms
    budgets: KitBudgets
    gateway: KitGateway
    internal_port: dict
    artifact_dir: str

    def port_for(self, role: str) -> int:
        """Private MCP port of the process that plays *role*.

        Raises
        ------
        ValueError
            If *role* is neither "police" nor "thief".
        """
        if role not in self.internal_port:
            raise ValueError(f"unknown role {role!r}; expected {POLICE!r} or {THIEF!r}")
        return self.internal_port[role]


def load_kit_config(config_dir: Path | str) -> KitConfig:
    """Load `<config_dir>/kit.json` into a `KitConfig`.

    Also reads `security.json` (for `group_id`) and cross-checks the signed
    terms against `game_params.json` and `scent.json` in the same directory.

    Raises
    ------
    KeyError
        If any required key or sub-block key is absent.
    TypeError
        If the file, a sub-block, or any leaf carries the wrong type.
    ValueError
        If `num_games_declared` is neither null nor a non-negative int, or if a
        terms leaf disagrees with the companion config file that also holds it.
    FileNotFoundError
        If kit.json, security.json, game_params.json or scent.json is missing.
    """
    directory = Path(config_dir)
    data = read_object(directory / KIT_CONFIG_FILE)
    terms = read_typed(
        KitTerms,
        require_key(data, KitKey.TERMS, source=KIT_CONFIG_SOURCE),
        source=KIT_CONFIG_SOURCE,
        coords=COORD_KEYS,
    )
    cross_check_terms(terms, directory)
    return KitConfig(
        version=require_str(data, KitKey.VERSION, source=KIT_CONFIG_SOURCE),
        protocol=require_str(data, KitKey.PROTOCOL, source=KIT_CONFIG_SOURCE),
        group_id=load_security_config(directory / SECURITY_FILE).team_code,
        group_name=require_str(data, KitKey.GROUP_NAME, source=KIT_CONFIG_SOURCE),
        members=read_members(data),
        wire_shape=require_str(data, KitKey.WIRE_SHAPE, source=KIT_CONFIG_SOURCE),
        scent_model=require_str(data, KitKey.SCENT_MODEL, source=KIT_CONFIG_SOURCE),
        info_mode=require_str(data, KitKey.INFO_MODE, source=KIT_CONFIG_SOURCE),
        num_games_declared=read_declared(data),
        terms=terms,
        budgets=read_typed(
            KitBudgets,
            require_key(data, KitKey.BUDGETS, source=KIT_CONFIG_SOURCE),
            source=KIT_CONFIG_SOURCE,
        ),
        gateway=read_typed(
            KitGateway,
            require_key(data, KitKey.GATEWAY, source=KIT_CONFIG_SOURCE),
            source=KIT_CONFIG_SOURCE,
        ),
        internal_port=read_ports(data),
        artifact_dir=require_str(data, KitKey.ARTIFACT_DIR, source=KIT_CONFIG_SOURCE),
    )
