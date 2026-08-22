"""The environment switches kit mode reads, and the two that are self-play ONLY.

Split from `runtime.py` at the Segal Table 5 150-code-line ceiling. Everything here answers a
question about how THIS process was started -- never about the game.

`PURSUIT_PROTOCOL` OVERRIDES THE FILE, DELIBERATELY, AND `kit.json` STILL DECIDES BY DEFAULT.
The shipped `protocol` is `pursuit-v1`, so the mere presence of a kit config changes nothing
until a human opts in. A rehearsal that had to edit the shipped file to run would leave the
tree one forgotten `git checkout` away from playing the wrong wire on league day.

TWO OVERRIDES ARE FENCED BEHIND `PURSUIT_SELF_PLAY=1`, AND THE FENCE IS THE FEATURE:

* `PURSUIT_KIT_NUM_GAMES_DECLARED` -- rule 38 (`docs/RULES.md:79`) makes a false games-played
  declaration an ABSOLUTE disqualification. A number that an environment variable could set
  during counted play is a number nobody entered on purpose. Outside self-play the variable is
  IGNORED WITH A WARNING and `require_declared_games` decides, which means a null `kit.json`
  leaf still refuses to start.
* `PURSUIT_KIT_SUB_GAMES` -- `terms.num_games` is one of the fourteen SIGNED terms and the App.
  F binding table fixes it at six. Shortening a counted series is a different match from the
  one both sides signed; shortening a loopback rehearsal is just a faster smoke test.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from pursuit.kit.config import KitConfig, load_kit_config, require_declared_games
from pursuit.kit.kit_config_fields import KIT_CONFIG_FILE

__all__ = ["KIT_PROTOCOL", "artifact_root", "declared_games", "kit_selected", "our_group_id",
           "self_play", "sub_games"]

_log = logging.getLogger(__name__)

#: The `kit.json` protocol token that selects the league kit's wire for a role process.
KIT_PROTOCOL = "reference-v3"

ENV_PROTOCOL = "PURSUIT_PROTOCOL"
ENV_SELF_PLAY = "PURSUIT_SELF_PLAY"
ENV_DECLARED = "PURSUIT_KIT_NUM_GAMES_DECLARED"
ENV_SUB_GAMES = "PURSUIT_KIT_SUB_GAMES"
ENV_ARTIFACT_DIR = "PURSUIT_KIT_ARTIFACT_DIR"
ENV_GROUP_SUFFIX = "PURSUIT_GROUP_ID_SUFFIX"
ENV_OPPONENT_URL = "PURSUIT_OPPONENT_URL"
ENV_OPPONENT_GROUP = "PURSUIT_OPPONENT_GROUP"

#: The value `PURSUIT_SELF_PLAY` must carry. Any other value is not self-play.
SELF_PLAY_ON = "1"

IGNORED_OVERRIDE = (
    "%s is set but %s is not %r, so it is IGNORED: a games-played declaration an environment "
    "variable can set during counted play is a number nobody entered on purpose (rule 38)"
)
IGNORED_LENGTH = (
    "%s is set but %s is not %r, so it is IGNORED: num_games is one of the fourteen SIGNED "
    "terms and a shortened counted series is a different match from the one both sides signed"
)
IGNORED_SUFFIX = (
    "%s is set but %s is not %r, so it is IGNORED: the group id is who we ARE on a counted "
    "wire, and both game_id and game_uid are derived from it (rule 45)"
)


def self_play() -> bool:
    """True only for an explicit `PURSUIT_SELF_PLAY=1` -- never for any other value."""
    return os.environ.get(ENV_SELF_PLAY) == SELF_PLAY_ON


def kit_selected(config_dir: Path | str) -> bool:
    """Does THIS role process speak the league kit's wire?

    `PURSUIT_PROTOCOL` wins when it is set; otherwise `kit.json`'s own `protocol` decides, and
    a directory with no `kit.json` at all is simply not in kit mode.
    """
    named = os.environ.get(ENV_PROTOCOL)
    if named:
        return named == KIT_PROTOCOL
    if not (Path(config_dir) / KIT_CONFIG_FILE).is_file():
        return False
    return load_kit_config(config_dir).protocol == KIT_PROTOCOL


def _whole(raw: str, label: str) -> int:
    """A non-negative int, or a ValueError naming the variable that carried the text."""
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{label} must be a whole number, got {raw!r}") from exc
    if value < 0:
        raise ValueError(f"{label} must not be negative, got {value}")
    return value


def declared_games(cfg: KitConfig) -> int:
    """The rule-38 games-played declaration. The env override is self-play only."""
    raw = os.environ.get(ENV_DECLARED)
    if raw and self_play():
        return _whole(raw, ENV_DECLARED)
    if raw:
        _log.warning(IGNORED_OVERRIDE, ENV_DECLARED, ENV_SELF_PLAY, SELF_PLAY_ON)
    return require_declared_games(cfg)


def sub_games() -> int | None:
    """How many sub-games to play, or None for the signed `terms.num_games`."""
    raw = os.environ.get(ENV_SUB_GAMES)
    if raw and self_play():
        return max(1, _whole(raw, ENV_SUB_GAMES))
    if raw:
        _log.warning(IGNORED_LENGTH, ENV_SUB_GAMES, ENV_SELF_PLAY, SELF_PLAY_ON)
    return None


def artifact_root(config_dir: Path | str, cfg: KitConfig) -> Path:
    """Where this process writes its series directories.

    `kit.json`'s `artifact_dir` is a repository-relative run-output path, so it is resolved
    against the repository root the config directory sits in rather than against the current
    working directory -- a run started from elsewhere would otherwise scatter a league series.
    `PURSUIT_KIT_ARTIFACT_DIR` overrides it outright, which is what keeps two loopback
    processes -- both deriving the SAME game_id -- from writing the same filenames at once.
    """
    named = os.environ.get(ENV_ARTIFACT_DIR)
    if named:
        return Path(named)
    return Path(config_dir).resolve().parent.parent / cfg.artifact_dir


def our_group_id(cfg: KitConfig) -> str:
    """Our team code (rule 45), plus the self-play suffix that makes two seats two teams.

    Fenced behind `PURSUIT_SELF_PLAY=1` for the same reason as the other two: the group id is
    who we ARE on a counted wire, it is what `game_id` and `game_uid` are derived from, and a
    suffix left exported would have us report a match under a team code nobody registered.
    """
    suffix = os.environ.get(ENV_GROUP_SUFFIX, "")
    if suffix and self_play():
        return f"{cfg.group_id}{suffix}"
    if suffix:
        _log.warning(IGNORED_SUFFIX, ENV_GROUP_SUFFIX, ENV_SELF_PLAY, SELF_PLAY_ON)
    return cfg.group_id
