"""`kit/runtime_env.py` -- the switches kit mode reads, and the fence around three of them.

The fence is the point. `PURSUIT_KIT_NUM_GAMES_DECLARED`, `PURSUIT_KIT_SUB_GAMES` and
`PURSUIT_GROUP_ID_SUFFIX` change a rule-38 declaration, a signed term and our own identity;
each is honoured ONLY under `PURSUIT_SELF_PLAY=1` and ignored with a warning otherwise, so a
variable left exported cannot quietly reshape a counted series.

The shipped `config/police` tree is read, never written.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from pursuit.kit.config import load_kit_config
from pursuit.kit.runtime_env import (
    ENV_ARTIFACT_DIR,
    ENV_DECLARED,
    ENV_GROUP_SUFFIX,
    ENV_PROTOCOL,
    ENV_SELF_PLAY,
    ENV_SUB_GAMES,
    KIT_PROTOCOL,
    SELF_PLAY_ON,
    artifact_root,
    declared_games,
    kit_selected,
    our_group_id,
    self_play,
    sub_games,
)

CONFIG_DIR = Path(__file__).resolve().parents[3] / "config" / "police"
CFG = load_kit_config(CONFIG_DIR)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    """Every case starts from an unset environment -- no test may inherit another's."""
    for name in (ENV_PROTOCOL, ENV_SELF_PLAY, ENV_DECLARED, ENV_SUB_GAMES,
                 ENV_ARTIFACT_DIR, ENV_GROUP_SUFFIX):
        monkeypatch.delenv(name, raising=False)


def arm(monkeypatch) -> None:
    monkeypatch.setenv(ENV_SELF_PLAY, SELF_PLAY_ON)


def test_self_play_is_the_exact_token_and_nothing_else(monkeypatch):
    assert self_play() is False
    monkeypatch.setenv(ENV_SELF_PLAY, "true")
    assert self_play() is False, "any other value is not self-play"
    arm(monkeypatch)
    assert self_play() is True


def test_the_shipped_config_is_not_in_kit_mode_and_the_env_overrides_it(monkeypatch):
    assert kit_selected(CONFIG_DIR) is False
    monkeypatch.setenv(ENV_PROTOCOL, KIT_PROTOCOL)
    assert kit_selected(CONFIG_DIR) is True
    monkeypatch.setenv(ENV_PROTOCOL, "pursuit-v1")
    assert kit_selected(CONFIG_DIR) is False


def test_a_directory_with_no_kit_config_is_simply_not_in_kit_mode(tmp_path):
    assert kit_selected(tmp_path) is False


def test_the_games_played_declaration_refuses_to_start_while_it_is_null():
    """The error case, and the whole reason the leaf ships as null (rule 38)."""
    with pytest.raises(ValueError, match="num_games_declared"):
        declared_games(CFG)


def test_the_declaration_override_is_honoured_only_under_self_play(monkeypatch, caplog):
    monkeypatch.setenv(ENV_DECLARED, "4")
    with pytest.raises(ValueError, match="num_games_declared"):
        declared_games(CFG)
    assert "IGNORED" in caplog.text
    arm(monkeypatch)
    assert declared_games(CFG) == 4


def test_the_declaration_override_refuses_text_and_negatives(monkeypatch):
    arm(monkeypatch)
    monkeypatch.setenv(ENV_DECLARED, "four")
    with pytest.raises(ValueError, match=ENV_DECLARED):
        declared_games(CFG)
    monkeypatch.setenv(ENV_DECLARED, "-1")
    with pytest.raises(ValueError, match="negative"):
        declared_games(CFG)


def test_the_series_length_override_is_honoured_only_under_self_play(monkeypatch, caplog):
    assert sub_games() is None
    monkeypatch.setenv(ENV_SUB_GAMES, "2")
    assert sub_games() is None and "IGNORED" in caplog.text
    arm(monkeypatch)
    assert sub_games() == 2


def test_the_group_suffix_is_honoured_only_under_self_play(monkeypatch, caplog):
    monkeypatch.setenv(ENV_GROUP_SUFFIX, "-opponent")
    assert our_group_id(CFG) == CFG.group_id and "IGNORED" in caplog.text
    arm(monkeypatch)
    assert our_group_id(CFG) == f"{CFG.group_id}-opponent"


def test_the_artifact_root_resolves_against_the_repository_the_config_lives_in(monkeypatch):
    assert artifact_root(CONFIG_DIR, CFG) == CONFIG_DIR.parent.parent / CFG.artifact_dir
    monkeypatch.setenv(ENV_ARTIFACT_DIR, "somewhere/else")
    assert artifact_root(CONFIG_DIR, CFG) == Path("somewhere/else")
