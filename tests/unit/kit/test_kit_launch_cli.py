"""`scripts/kit_launch.py` -- the loopback rehearsal's parser and the two environments.

No process is started here: `main()` is the one function that spawns anything and it is left
to the live path. What IS asserted offline is the part that decides whether the rehearsal can
work at all -- that the two seats dial EACH OTHER's ports rather than their own, that exactly
one of them wears the `-opponent` suffix, and that each names the other's group id.

The shipped `config/police` tree is read, never written.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_SCRIPTS_DIR = Path(__file__).resolve().parents[3] / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from kit_launch import (  # noqa: E402
    OPPONENT_SUFFIX,
    REHEARSAL_DECLARED,
    parse_args,
    seat_env,
)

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

CONFIG_DIR = Path(__file__).resolve().parents[3] / "config" / "police"
CFG = load_kit_config(CONFIG_DIR)


def envs(tmp_path, argv=("--self-play", "--sub-games", "2")):
    args = parse_args(list(argv))
    return {role: seat_env(role, CFG, root=tmp_path, args=args) for role in (POLICE, THIEF)}


def test_self_play_is_required_and_declares_nothing_by_default():
    with pytest.raises(SystemExit):
        parse_args([])
    args = parse_args(["--self-play"])
    assert args.self_play and args.sub_games is None
    assert args.declared_games == REHEARSAL_DECLARED


def test_both_seats_are_armed_for_the_kit_wire_and_for_self_play(tmp_path):
    for env in envs(tmp_path).values():
        assert env[ENV_PROTOCOL] == KIT_PROTOCOL
        assert env[ENV_SELF_PLAY] == SELF_PLAY_ON
        assert env[ENV_DECLARED] == str(REHEARSAL_DECLARED)
        assert env[ENV_SUB_GAMES] == "2"


def test_each_seat_dials_the_other_seats_internal_port(tmp_path):
    """The rehearsal's whole trick, and the one that is silently wrong when it is wrong."""
    seats = envs(tmp_path)
    assert seats[POLICE][ENV_OPPONENT_URL] == CFG.gateway.thief_url
    assert seats[THIEF][ENV_OPPONENT_URL] == CFG.gateway.police_url
    assert seats[POLICE][ENV_OPPONENT_URL] != seats[THIEF][ENV_OPPONENT_URL]


def test_exactly_one_seat_wears_the_opponent_suffix(tmp_path):
    seats = envs(tmp_path)
    assert ENV_GROUP_SUFFIX not in seats[POLICE]
    assert seats[THIEF][ENV_GROUP_SUFFIX] == OPPONENT_SUFFIX


def test_each_seat_names_the_other_as_its_opponent_group(tmp_path):
    seats = envs(tmp_path)
    assert seats[POLICE][ENV_OPPONENT_GROUP] == f"{CFG.group_id}{OPPONENT_SUFFIX}"
    assert seats[THIEF][ENV_OPPONENT_GROUP] == CFG.group_id


def test_each_seat_writes_its_own_artifact_subtree(tmp_path):
    """Both seats derive the SAME game_id: one shared directory is two writers, one filename."""
    seats = envs(tmp_path)
    assert seats[POLICE][ENV_ARTIFACT_DIR] != seats[THIEF][ENV_ARTIFACT_DIR]
    assert seats[POLICE][ENV_ARTIFACT_DIR].endswith(POLICE)


def test_a_full_length_rehearsal_names_no_series_length(tmp_path):
    """The error case in the other direction: no `--sub-games` must not pin a shorter series."""
    seats = envs(tmp_path, argv=("--self-play",))
    assert ENV_SUB_GAMES not in seats[POLICE] and ENV_SUB_GAMES not in seats[THIEF]
