"""`pursuit.kit.scent` against the kit's CORE pheromone fixture, case for case.

`vectors/pheromone.json` is copied byte-for-byte from the third-party interop kit
(`vectors/pheromone.json`, status CORE); nothing in the kit was executed to produce
it. Every emit and decay case below is driven from that file rather than retyped, so
a drifting port fails here and not on league day.

THE TEST THAT EARNS ITS KEEP IS `test_first_turn_sends_the_decayed_field`. The raw
emission (0.9 / 0.6 / 0.3) and the field that actually crosses the wire on the
emitting turn (0.8 / 0.5 / 0.2) are both pinned by the kit, in different fixtures, and
sending the first where the second belongs is byte-incompatible in a way every other
check here would still pass.
"""

from __future__ import annotations

import json
import pathlib

import pytest

from pursuit.kit.scent import (
    BOOK_MODEL,
    REFERENCE_MODEL,
    Trail,
    smell_decay,
    smell_emit,
)

VECTORS = pathlib.Path(__file__).parent / "vectors"
PHEROMONE = json.loads((VECTORS / "pheromone.json").read_text(encoding="utf-8"))
BOARD, GRID, INTENSITY, DECAY, MIN_CENTER = 7, 5, 0.9, 0.1, 0.5


def _trail(model: str = REFERENCE_MODEL, **overrides) -> Trail:
    params = {"field_size": GRID, "emit_intensity": INTENSITY, "decay_per_step": DECAY,
              "min_center_intensity": MIN_CENTER}
    params.update(overrides)
    return Trail(model, BOARD, **params)


@pytest.mark.parametrize("case", PHEROMONE["emit"], ids=lambda c: c["note"])
def test_emit_matches_the_pinned_vector(case: dict) -> None:
    got = smell_emit(case["center"], case["intensity"], case["grid_size"], case["board_size"])
    assert got == case["field"]


@pytest.mark.parametrize("case", PHEROMONE["decay"], ids=lambda c: c["note"])
def test_decay_matches_the_pinned_vector(case: dict) -> None:
    assert smell_decay(case["before"], case["decay"]) == case["after"]


def test_corner_emission_is_clipped_not_folded_back() -> None:
    """Out-of-board cells are dropped, so the corner field is 9 cells and not 25."""
    field = smell_emit([0, 0], INTENSITY, GRID, BOARD)
    assert len(field) == 9
    assert all(0 <= int(r) < BOARD and 0 <= int(c) < BOARD
               for r, c in (key.split(",") for key in field))


def test_decay_keeps_a_cell_that_lands_on_zero() -> None:
    """The pinned decay function does NOT filter; `Trail` filters afterwards."""
    assert smell_decay({"1,1": 0.05}, DECAY) == {"1,1": 0.0}


def test_first_turn_sends_the_decayed_field() -> None:
    """0.8 / 0.5 / 0.2 on the wire -- not the raw 0.9 / 0.6 / 0.3 of the emission."""
    wire = _trail().full_turn((3, 3))
    raw = smell_emit([3, 3], INTENSITY, GRID, BOARD)
    assert wire == {key: value for key, value in smell_decay(raw, DECAY).items() if value > 0.0}
    assert (wire["3,3"], wire["3,2"], wire["3,1"]) == (0.8, 0.5, 0.2)
    assert raw["3,3"] == 0.9


def test_trail_is_cumulative_and_merges_by_max() -> None:
    """A second turn one cell east keeps the old trail, decayed, and never lowers a cell."""
    trail = _trail()
    first = trail.full_turn((3, 3))
    second = trail.full_turn((3, 4))
    assert second["3,4"] == 0.8
    assert second["3,3"] == 0.7
    assert second["1,1"] < first["1,1"]
    assert set(first) < set(second)


def test_trail_drops_cells_that_decay_away() -> None:
    """A cell no fresh emission reaches falls off the wire once it is no longer > 0."""
    trail = _trail()
    trail.full_turn((0, 0))
    for _ in range(8):
        grid = trail.full_turn((6, 6))
    assert "0,0" not in grid
    assert all(value > 0.0 for value in grid.values())


def test_snapshot_is_a_copy_not_the_live_field() -> None:
    trail = _trail()
    grid = trail.full_turn((3, 3))
    grid["3,3"] = 99.0
    assert trail.snapshot()["3,3"] == 0.8


def test_min_center_intensity_gates_the_whole_emission() -> None:
    """Configured `emit_intensity` below the floor: nothing is emitted, ever."""
    trail = _trail(emit_intensity=0.4)
    assert trail.full_turn((3, 3)) == {}


def test_min_center_gate_only_stops_emission_not_decay() -> None:
    """A trail already carrying scent keeps decaying once emission is switched off."""
    trail = _trail()
    trail.full_turn((3, 3))
    trail.min_center_intensity = 1.0
    assert trail.full_turn((3, 3))["3,3"] == 0.7


def test_trail_refuses_an_unknown_model() -> None:
    with pytest.raises(ValueError, match="unknown scent model 'gaussian_v9'"):
        _trail(model="gaussian_v9")


def test_both_registered_models_are_selectable() -> None:
    assert _trail().model_name == REFERENCE_MODEL
    assert _trail(model=BOOK_MODEL).model_name == BOOK_MODEL
