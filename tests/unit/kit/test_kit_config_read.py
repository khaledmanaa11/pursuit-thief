"""The three validators kit.json's loader is built on.

`read_typed` treats the dataclass AS the schema, so the cases below are about
that identity: a declared field is a required key, a declared type picks the
validator, and a type nothing validates is an error rather than a silent pass.
"""

from __future__ import annotations

import dataclasses

import pytest

from pursuit.kit.kit_config_fields import KitBudgets, KitGateway, KitTerms
from pursuit.kit.kit_config_read import cross_check_terms, read_typed, require_coord
from tests.unit.kit.kit_config_fixtures import kit_dir
from tests.unit.kit.test_kit_config_fields import GATEWAY, TERMS

SOURCE = "kit.json"
GATEWAY_BODY = {
    "public_port": 8001,
    "police_url": "http://127.0.0.1:8011/mcp",
    "thief_url": "http://127.0.0.1:8012/mcp",
}


@dataclasses.dataclass(frozen=True)
class _Unvalidatable:
    """A block whose field is annotated with a type `read_typed` cannot read."""

    flag: bool


def test_require_coord_returns_a_row_col_tuple() -> None:
    assert require_coord({"cop_start": [0, 6]}, "cop_start", source=SOURCE) == (0, 6)


def test_require_coord_names_an_absent_key() -> None:
    with pytest.raises(KeyError, match="cop_start"):
        require_coord({}, "cop_start", source=SOURCE)


@pytest.mark.parametrize(
    "value", [[3], [3, 3, 3], (3, 3), "3,3", [3, "3"], [True, 3], None],
)
def test_require_coord_refuses_anything_but_two_ints(value: object) -> None:
    """Bools are refused explicitly: `True` is an `int` and would pass silently."""
    with pytest.raises(TypeError, match="thief_start"):
        require_coord({"thief_start": value}, "thief_start", source=SOURCE)


def test_read_typed_builds_a_block_from_its_own_field_names() -> None:
    assert read_typed(KitGateway, GATEWAY_BODY, source=SOURCE) == GATEWAY


def test_read_typed_treats_a_declared_field_as_a_required_key() -> None:
    body = {key: value for key, value in GATEWAY_BODY.items() if key != "thief_url"}
    with pytest.raises(KeyError, match="thief_url"):
        read_typed(KitGateway, body, source=SOURCE)


def test_read_typed_refuses_a_block_that_is_not_an_object() -> None:
    with pytest.raises(TypeError, match="KitBudgets"):
        read_typed(KitBudgets, ["turn_timeout", 180.0], source=SOURCE)


def test_read_typed_refuses_a_wrongly_typed_leaf() -> None:
    with pytest.raises(TypeError, match="public_port"):
        read_typed(KitGateway, {**GATEWAY_BODY, "public_port": "8001"}, source=SOURCE)


def test_read_typed_refuses_a_field_it_has_no_validator_for() -> None:
    """A block cannot gain an unreadable field and load anyway."""
    with pytest.raises(TypeError, match="flag"):
        read_typed(_Unvalidatable, {"flag": True}, source=SOURCE)


def test_read_typed_reads_coordinate_fields_through_require_coord() -> None:
    body = {field.name: getattr(TERMS, field.name) for field in dataclasses.fields(KitTerms)}
    body["thief_start"] = [3, 3]
    body["cop_start"] = [0, 0]
    assert read_typed(KitTerms, body, source=SOURCE, coords=("thief_start", "cop_start")) == TERMS


def test_cross_check_passes_on_the_shipped_numbers(tmp_path) -> None:
    assert cross_check_terms(TERMS, kit_dir(tmp_path)) is None


@pytest.mark.parametrize(
    ("field", "value", "other", "attr"),
    [
        ("board_size", 8, "game_params.json", "board_size"),
        ("max_steps", 40, "game_params.json", "move_ceiling"),
        ("survival_threshold", 20, "game_params.json", "survival_threshold"),
        ("barriers_max", 13, "game_params.json", "barrier_quota"),
        ("cop_start", (1, 1), "game_params.json", "cop_start"),
        ("emit_intensity", 0.8, "scent.json", "source"),
        ("decay_per_step", 0.2, "scent.json", "decay"),
        ("smell_grid_size", 7, "scent.json", "window"),
    ],
)
def test_cross_check_names_the_key_the_file_and_both_values(
    tmp_path, field: str, value: object, other: str, attr: str
) -> None:
    drifted = dataclasses.replace(TERMS, **{field: value})
    with pytest.raises(ValueError) as excinfo:
        cross_check_terms(drifted, kit_dir(tmp_path))
    message = str(excinfo.value)
    assert f"terms.{field}" in message
    assert other in message and f"'{attr}'" in message
    assert repr(value) in message


def test_cross_check_needs_the_companion_files_to_exist(tmp_path) -> None:
    (tmp_path / "empty").mkdir()
    with pytest.raises(FileNotFoundError):
        cross_check_terms(TERMS, tmp_path / "empty")
