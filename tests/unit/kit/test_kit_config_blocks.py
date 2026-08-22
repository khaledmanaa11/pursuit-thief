"""kit.json's four hand-read leaves, and the rule-38 refusal beside one of them.

`require_declared_games` is exercised against real `KitConfig` objects in
`test_config.py`; here it is driven by a stand-in so the two cases that
matter -- a number and a null -- are stated without a config tree in sight.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import pytest

from pursuit.kit.kit_config_blocks import (
    COMPANION_FILES,
    RUNBOOK,
    read_declared,
    read_members,
    read_object,
    read_ports,
    require_declared_games,
)
from tests.unit.kit.kit_config_fixtures import SHIPPED

SOURCE = "kit.json"


@dataclass(frozen=True)
class _Declaration:
    """Just the leaf `require_declared_games` reads, so the test needs no tree."""

    num_games_declared: int | None


def _write(tmp_path, text: str):
    path = tmp_path / "kit.json"
    path.write_text(text, encoding="utf-8")
    return path


def test_companion_files_are_the_four_the_loader_opens() -> None:
    assert COMPANION_FILES == ("kit.json", "security.json", "game_params.json", "scent.json")
    for name in COMPANION_FILES:
        assert (SHIPPED / "police" / name).is_file()


def test_read_object_parses_an_object(tmp_path) -> None:
    assert read_object(_write(tmp_path, '{"version": "1.00"}')) == {"version": "1.00"}


def test_read_object_refuses_a_top_level_array(tmp_path) -> None:
    with pytest.raises(TypeError, match=SOURCE):
        read_object(_write(tmp_path, "[]"))


def test_read_object_refuses_invalid_json(tmp_path) -> None:
    with pytest.raises(json.JSONDecodeError):
        read_object(_write(tmp_path, "{oops}"))


def test_read_object_lets_a_missing_file_surface(tmp_path) -> None:
    with pytest.raises(FileNotFoundError):
        read_object(tmp_path / "absent.json")


def test_read_members_returns_a_tuple_of_names() -> None:
    assert read_members({"members": ["Khaled", "Mohammad"]}) == ("Khaled", "Mohammad")


def test_read_members_accepts_the_shipped_empty_roster() -> None:
    """Empty is a stated absence a human still fills; it is not a default."""
    assert read_members({"members": []}) == ()


def test_read_members_needs_the_key_to_be_present() -> None:
    with pytest.raises(KeyError, match="members"):
        read_members({})


@pytest.mark.parametrize("value", ["Khaled", {"a": 1}, None])
def test_read_members_refuses_a_non_list(value: object) -> None:
    with pytest.raises(TypeError, match="members"):
        read_members({"members": value})


def test_read_members_refuses_a_non_string_name() -> None:
    with pytest.raises(TypeError, match="17"):
        read_members({"members": ["Khaled", 17]})


def test_read_declared_accepts_null_and_a_count() -> None:
    assert read_declared({"num_games_declared": None}) is None
    assert read_declared({"num_games_declared": 0}) == 0
    assert read_declared({"num_games_declared": 42}) == 42


def test_read_declared_needs_the_key_present_which_is_not_the_same_as_null() -> None:
    with pytest.raises(KeyError, match="num_games_declared"):
        read_declared({})


@pytest.mark.parametrize("value", [-1, True, False, "6", 6.0, [6]])
def test_read_declared_refuses_anything_that_is_not_a_count(value: object) -> None:
    """`True` would otherwise become a declaration of one game played."""
    with pytest.raises(ValueError, match="num_games_declared"):
        read_declared({"num_games_declared": value})


def test_read_ports_reads_exactly_the_two_seats() -> None:
    block = {"internal_port": {"police": 8011, "thief": 8012, "referee": 9000}}
    assert read_ports(block) == {"police": 8011, "thief": 8012}


def test_read_ports_needs_both_seats() -> None:
    with pytest.raises(KeyError, match="thief"):
        read_ports({"internal_port": {"police": 8011}})


@pytest.mark.parametrize(
    "block", [["police", "thief"], "8011", {"police": "8011", "thief": 8012}],
)
def test_read_ports_refuses_a_block_that_is_not_two_ints(block: object) -> None:
    with pytest.raises(TypeError):
        read_ports({"internal_port": block})


def test_require_declared_games_returns_the_number_a_human_entered() -> None:
    assert require_declared_games(_Declaration(num_games_declared=17)) == 17
    assert require_declared_games(_Declaration(num_games_declared=0)) == 0


def test_require_declared_games_refuses_null_and_names_the_runbook() -> None:
    """Rule 38 makes a false games-played number an ABSOLUTE disqualification,
    so the refusal names the human procedure rather than guessing a value."""
    with pytest.raises(ValueError) as excinfo:
        require_declared_games(_Declaration(num_games_declared=None))
    message = str(excinfo.value)
    assert RUNBOOK in message
    assert "rule 38" in message.lower()
