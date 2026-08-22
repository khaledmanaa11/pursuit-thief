"""`pursuit.kit.scent_book` against the kit's PROMOTED book fixture, field by field.

`vectors/scent_book_v3.json` is copied byte-for-byte from the third-party interop kit
(status PROMOTED); nothing in the kit was executed. The emits, the three-turn field
walk and the divergence case are driven from that file, and compared with `==` and no
tolerance -- the model rounds nothing, so a tolerant comparison here would hide
exactly the last-bit drift the fixture exists to catch. The scalar traces and the two
probes are in `test_scent_book_scalars.py`; this file is the field-level half.

The `field_walk` turns are also replayed through `Trail(BOOK_MODEL, ...)`, which is
what proves the selectable model is wired to the ported arithmetic and not to a second
copy of it.
"""

from __future__ import annotations

import json
import pathlib

import pytest

from pursuit.kit.scent import BOOK_MODEL, Trail, smell_emit
from pursuit.kit.scent_book import BOOK_KERNEL, KERNEL_RADIUS, book_full_turn, book_kernel_delta

VECTORS = pathlib.Path(__file__).parent / "vectors"
BOOK = json.loads((VECTORS / "scent_book_v3.json").read_text(encoding="utf-8"))
WALK = BOOK["field_walk"]
RHO, PEAK, BOARD = WALK["rho"], WALK["center_intensity"], WALK["board_size"]


def _book_trail() -> Trail:
    return Trail(BOOK_MODEL, BOARD, field_size=5, emit_intensity=PEAK,
                 decay_per_step=RHO, min_center_intensity=0.5)


def test_kernel_is_book_figure_4_verbatim() -> None:
    assert [list(row) for row in BOOK_KERNEL] == BOOK["kernel"]


def test_kernel_delta_reads_the_table_row_offset_first() -> None:
    assert book_kernel_delta(0, 0) == 0.9
    assert book_kernel_delta(-2, 1) == 0.14
    assert book_kernel_delta(2, -2) == 0.04


@pytest.mark.parametrize("offset", [(3, 0), (0, -3), (2, 3), (-9, -9)])
def test_kernel_delta_is_zero_outside_the_printed_table(offset: tuple[int, int]) -> None:
    """The guard is load-bearing: an old hot cell outside the 5x5 decays, it is not dropped."""
    assert book_kernel_delta(*offset) == 0.0
    assert max(abs(offset[0]), abs(offset[1])) > KERNEL_RADIUS


@pytest.mark.parametrize("case", BOOK["emit"], ids=lambda c: c["note"])
def test_book_emit_matches_the_pinned_vector(case: dict) -> None:
    assert book_full_turn({}, case["center"], RHO, PEAK, BOARD) == case["field"]


def test_book_field_walk_matches_every_pinned_turn() -> None:
    field: dict[str, float] = {}
    for turn in WALK["turns"]:
        field = book_full_turn(field, turn["center"], RHO, PEAK, BOARD)
        assert field == turn["field"], f"turn {turn['turn']}"


def test_trail_book_model_reproduces_the_pinned_walk() -> None:
    trail = _book_trail()
    for turn in WALK["turns"]:
        assert trail.full_turn(tuple(turn["center"])) == turn["field"]


def test_book_field_keeps_a_previously_hot_cell_outside_the_footprint() -> None:
    """`(1,1)` is in the first turn's footprint and outside the third's, and survives."""
    third = WALK["turns"][2]["field"]
    assert "1,1" in third
    assert third["1,1"] < WALK["turns"][0]["field"]["1,1"]


def test_book_field_is_clipped_to_the_board() -> None:
    corner = book_full_turn({}, [0, 0], RHO, PEAK, BOARD)
    assert len(corner) == 9
    assert corner["0,0"] == PEAK


def test_the_two_models_diverge_on_the_same_cell() -> None:
    """Note the asymmetry the fixture pins: the reference side is the RAW emission."""
    case = BOOK["divergence_vs_reference"]
    reference = smell_emit(case["center"], 0.9, 5, BOARD)
    book = book_full_turn({}, case["center"], RHO, PEAK, BOARD)
    assert reference == case["subtractive_chebyshev_v1"]
    assert book == case["multiplicative_book_v1"]
    assert reference != book and case["identical"] is False


def test_book_full_turn_refuses_a_field_key_it_cannot_parse() -> None:
    with pytest.raises(ValueError, match="'3;3'"):
        book_full_turn({"3;3": 0.5}, [3, 3], RHO, PEAK, BOARD)
