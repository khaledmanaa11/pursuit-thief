"""`load_kit_config` -- the shipped kit.json loads, and every refusal refuses.

The happy path deliberately asserts against a COPY OF THE REAL FILE (see
`kit_config_fixtures`): the point is that `config/<role>/kit.json` and its
loader still agree, which a hand-written body could not tell us.
"""

from __future__ import annotations

import json

import pytest

from pursuit.kit.config import KIT_CONFIG_SOURCE, RUNBOOK, KitKey, load_kit_config
from pursuit.kit.kit_config_blocks import require_declared_games
from tests.unit.kit.kit_config_fixtures import (
    SHIPPED,
    kit_dir,
    shipped_body,
    with_term,
    with_value,
    without,
)

TOP_LEVEL = tuple(
    sorted(value for name, value in vars(KitKey).items() if not name.startswith("_"))
)


def test_the_shipped_police_kit_json_loads(tmp_path) -> None:
    cfg = load_kit_config(kit_dir(tmp_path))
    assert (cfg.version, cfg.protocol, cfg.wire_shape) == ("1.00", "pursuit-v1", "reference-v3")
    assert cfg.terms.board_size == cfg.terms.smell_grid_size + 2
    assert cfg.budgets.audit_wait == cfg.budgets.turn_timeout
    assert cfg.gateway.url_for("police").endswith(f"{cfg.port_for('police')}/mcp")
    assert cfg.artifact_dir.startswith("game_artifacts/")
    # The roster was filled by a human on 2026-08-23 (runbook Sec2.1): non-empty names only.
    assert cfg.members and all(isinstance(m, str) and m for m in cfg.members)


def test_the_group_id_is_security_jsons_team_code_not_a_kit_json_leaf(tmp_path) -> None:
    """Rule 45's team code has exactly one home; kit.json carries only the name."""
    directory = kit_dir(tmp_path)
    security = directory / "security.json"
    body = json.loads(security.read_text(encoding="utf-8"))
    body["team_code"] = "renamed-here"
    security.write_text(json.dumps(body), encoding="utf-8")
    assert "group_id" not in shipped_body()
    assert load_kit_config(directory).group_id == "renamed-here"


def test_underscore_keys_are_documentation_and_are_never_read(tmp_path) -> None:
    body = with_value("_sources", {"_note": "replaced by nonsense"})
    assert load_kit_config(kit_dir(tmp_path, body)).version == "1.00"


@pytest.mark.parametrize("key", TOP_LEVEL)
def test_a_missing_top_level_key_is_a_keyerror_naming_it(tmp_path, key: str) -> None:
    """No leaf has a default -- not even `members`, which a human fills by hand."""
    with pytest.raises(KeyError) as excinfo:
        load_kit_config(kit_dir(tmp_path, without(key)))
    assert key in str(excinfo.value)
    assert KIT_CONFIG_SOURCE in str(excinfo.value)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("version", 1.0),
        ("protocol", ["reference-v3"]),
        ("members", "khaled"),
        ("members", ["khaled", 17]),
        ("internal_port", ["police", "thief"]),
        ("internal_port", {"police": "8011", "thief": 8012}),
        ("terms", []),
        ("budgets", "180"),
        ("gateway", None),
    ],
)
def test_a_wrongly_typed_value_is_a_typeerror(tmp_path, key: str, value: object) -> None:
    with pytest.raises(TypeError):
        load_kit_config(kit_dir(tmp_path, with_value(key, value)))


def test_a_kit_json_that_is_not_an_object_is_a_typeerror(tmp_path) -> None:
    directory = kit_dir(tmp_path)
    (directory / "kit.json").write_text("[1, 2, 3]", encoding="utf-8")
    with pytest.raises(TypeError, match=KIT_CONFIG_SOURCE):
        load_kit_config(directory)


def test_a_missing_config_directory_is_a_filenotfounderror(tmp_path) -> None:
    with pytest.raises(FileNotFoundError):
        load_kit_config(tmp_path / "nowhere")


@pytest.mark.parametrize(
    ("key", "value", "other"),
    [
        ("board_size", 8, "game_params.json"),
        ("max_steps", 30, "game_params.json"),
        ("barriers_max", 20, "game_params.json"),
        ("thief_start", [0, 1], "game_params.json"),
        ("emit_intensity", 0.5, "scent.json"),
        ("decay_per_step", 0.25, "scent.json"),
        ("smell_grid_size", 3, "scent.json"),
    ],
)
def test_terms_that_disagree_with_a_companion_file_are_refused(
    tmp_path, key: str, value: object, other: str
) -> None:
    """The terms are SIGNED: a seat that signs 7 and plays 8 fails the audit."""
    with pytest.raises(ValueError) as excinfo:
        load_kit_config(kit_dir(tmp_path, with_term(key, value)))
    assert f"terms.{key}" in str(excinfo.value)
    assert other in str(excinfo.value)


@pytest.mark.parametrize("value", [-1, True, "6", 6.0])
def test_a_num_games_declared_that_is_not_a_count_is_refused(tmp_path, value: object) -> None:
    with pytest.raises(ValueError, match=KitKey.NUM_GAMES_DECLARED):
        load_kit_config(kit_dir(tmp_path, with_value("num_games_declared", value)))


def test_num_games_declared_ships_null_and_loading_still_succeeds(tmp_path) -> None:
    """Reading the terms is not starting a game; only the latter needs the number."""
    assert shipped_body()["num_games_declared"] is None
    assert load_kit_config(kit_dir(tmp_path)).num_games_declared is None


def test_require_declared_games_refuses_null_and_names_the_runbook(tmp_path) -> None:
    """Rule 38: a false games-played number is an ABSOLUTE disqualification, so
    nothing may default it -- the refusal points at the human procedure."""
    cfg = load_kit_config(kit_dir(tmp_path))
    with pytest.raises(ValueError) as excinfo:
        require_declared_games(cfg)
    assert RUNBOOK in str(excinfo.value)
    assert RUNBOOK == "docs/phases/phase-9/KIT-LEAGUE-RUNBOOK.md"


def test_require_declared_games_returns_a_number_a_human_entered(tmp_path) -> None:
    cfg = load_kit_config(kit_dir(tmp_path, with_value("num_games_declared", 17)))
    assert require_declared_games(cfg) == 17


def test_port_for_knows_both_seats_and_refuses_a_third(tmp_path) -> None:
    cfg = load_kit_config(kit_dir(tmp_path))
    assert cfg.port_for("police") != cfg.port_for("thief")
    with pytest.raises(ValueError, match="referee"):
        cfg.port_for("referee")


def test_the_two_shipped_kit_files_are_byte_identical() -> None:
    """D-77: both seats sign the same terms, so a per-role difference would be
    a per-role protocol. Compared as BYTES, not as parsed JSON: a reordered or
    reformatted copy is already a copy that can drift."""
    police = (SHIPPED / "police" / "kit.json").read_bytes()
    thief = (SHIPPED / "thief" / "kit.json").read_bytes()
    assert police == thief
