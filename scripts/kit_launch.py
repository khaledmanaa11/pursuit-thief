"""Loopback self-play on the kit wire: this repo's two seats, pointed at each other.

    uv run python scripts/kit_launch.py --self-play --sub-games 2

WHAT IT IS. A rehearsal, and the fastest end-to-end proof that `reference-v3` works here: two
`pursuit.main` processes, no gateway, no tunnel, no mail, each dialling the other's internal
MCP port. It coordinates nothing (`scripts/dev_launch.py`'s rule): it spawns two standalone
commands, hands each its own environment, and waits.

WHAT MAKES IT A REHEARSAL RATHER THAN A GAME, STATED OUT LOUD:

* **The two seats present as two teams.** The thief process appends `-opponent` to our team
  code so `game_id` and `game_uid` have two ids to sort. A suffixed group id is refused
  outside self-play (`kit/runtime_env.py`), because it is who we ARE on a counted wire.
* **The seats are PINNED.** A league series alternates roles every sub-game; each of our
  processes has one brain and one role, so an alternating schedule would ask the police
  process to play thief. Under `--self-play` every sub-game is played in the process's own
  seat, and the per-sub-game handshake is the only barrier between them.
* **Zero counted games are declared.** Rule 38 is about counted play and a rehearsal is not
  counted (rule 52), so the declaration sealed into these records is `0`. Pass
  `--declared-games` to rehearse the real number before a league day.
* **Each seat writes its OWN artifact directory.** Both derive the same `game_id`, so one
  shared directory would mean two processes writing identical filenames at once.

Nothing here reads a game rule or a numeric parameter: the ports, the URLs and the team code
all come out of `config/<role>/kit.json` and `security.json`.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "src"))

from pursuit.kit.config import load_kit_config  # noqa: E402
from pursuit.kit.runtime_env import (  # noqa: E402
    ENV_ARTIFACT_DIR,
    ENV_DECLARED,
    ENV_GROUP_SUFFIX,
    ENV_OPPONENT_GROUP,
    ENV_OPPONENT_URL,
    ENV_PROTOCOL,
    ENV_SELF_PLAY,
    ENV_SUB_GAMES,
    KIT_PROTOCOL,
    SELF_PLAY_ON,
)
from pursuit.shared.roles import POLICE, THIEF  # noqa: E402

#: What the thief process appends to our team code so the pair has two ids to sort.
OPPONENT_SUFFIX = "-opponent"
#: Where a rehearsal's artifacts go, one subtree per seat, under `kit.json`'s artifact_dir.
SELF_PLAY_SUBDIR = "self_play"
#: A rehearsal represents no counted league game (rule 52).
REHEARSAL_DECLARED = 0

CONFIG_FOR = {POLICE: "config/police", THIEF: "config/thief"}
BANNER = "=== KIT SELF-PLAY: {games} sub-game(s), seats pinned, nothing counted ==="
EXIT_LINE = "=== {role}: exit {code} ==="
ARTIFACT_LINE = "=== artifacts: {path} ==="


def parse_args(argv: list[str]) -> argparse.Namespace:
    """`--self-play` is required and is the only mode: this script never plays a stranger."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--self-play", action="store_true", required=True,
                        help="required: our own two seats against each other over loopback")
    parser.add_argument("--sub-games", type=int, default=None,
                        help="how many sub-games to rehearse; the signed num_games by default")
    parser.add_argument("--declared-games", type=int, default=REHEARSAL_DECLARED,
                        help="the rule-38 games-played declaration sealed into step 0; a "
                             "rehearsal declares 0 because it counts for nothing")
    return parser.parse_args(argv)


def seat_env(role: str, cfg, *, root: Path, args: argparse.Namespace) -> dict:
    """The environment ONE seat is started with. The two differ in exactly four values."""
    theirs = THIEF if role == POLICE else POLICE
    suffixed = f"{cfg.group_id}{OPPONENT_SUFFIX}"
    env = {
        ENV_PROTOCOL: KIT_PROTOCOL,
        ENV_SELF_PLAY: SELF_PLAY_ON,
        ENV_DECLARED: str(args.declared_games),
        ENV_OPPONENT_URL: cfg.gateway.url_for(theirs),
        ENV_OPPONENT_GROUP: suffixed if role == POLICE else cfg.group_id,
        ENV_ARTIFACT_DIR: str(root / role),
    }
    if role == THIEF:
        env[ENV_GROUP_SUFFIX] = OPPONENT_SUFFIX
    if args.sub_games is not None:
        env[ENV_SUB_GAMES] = str(args.sub_games)
    return env


def spawn(role: str, env: dict) -> subprocess.Popen:
    """One standalone `pursuit.main` process -- the same command a league day uses."""
    command = [sys.executable, "-m", "pursuit.main", "--config-dir", CONFIG_FOR[role]]
    return subprocess.Popen(command, cwd=str(_REPO_ROOT), env={**os.environ, **env})


def main(argv: list[str] | None = None) -> int:
    """Start both seats, wait for both, and report. Non-zero if either seat did not settle."""
    args = parse_args(sys.argv[1:] if argv is None else argv)
    cfg = load_kit_config(_REPO_ROOT / CONFIG_FOR[POLICE])
    root = _REPO_ROOT / cfg.artifact_dir / SELF_PLAY_SUBDIR
    print(BANNER.format(games=args.sub_games if args.sub_games else cfg.terms.num_games))

    running = {role: spawn(role, seat_env(role, cfg, root=root, args=args))
               for role in (POLICE, THIEF)}
    codes = {}
    try:
        for role, process in running.items():
            codes[role] = process.wait()
    except KeyboardInterrupt:
        for process in running.values():
            if process.poll() is None:
                process.terminate()
        for process in running.values():
            process.wait()
        return 1
    for role in (POLICE, THIEF):
        print(EXIT_LINE.format(role=role, code=codes.get(role)))
    print(ARTIFACT_LINE.format(path=root))
    return max(codes.values()) if codes else 1


if __name__ == "__main__":
    raise SystemExit(main())
