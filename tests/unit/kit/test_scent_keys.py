"""`pursuit.kit.scent_keys`: the `"r,c"` wire key, and what an inbound grid may be.

The grid-format cases of the kit's `vectors/smell_binding.json` live here: the key is
a STRING, so canonical JSON sorts it lexicographically and `"10,1"` precedes `"2,3"`.
That ordering is asserted below against `json.dumps(..., sort_keys=True)` directly
rather than through this package's canonical helper, because it is a property of JSON
that our helper must inherit -- not something either module gets to define.

`parse_smell_grid` is a boundary: everything it reads was written by an opponent. It
refuses what it cannot represent and names the offending key or value, and it refuses
NOTHING else -- no bounds check, no range check -- because the reference peer does not
check either and pre-judging a foreign field forfeits a legal game.
"""

from __future__ import annotations

import json

import pytest

from pursuit.kit.scent_keys import grid_key, parse_key, parse_smell_grid

WIDE_GRID = {"2,3": 0.9, "2,4": 0.6, "10,1": 0.3}


def test_grid_key_renders_row_first_with_no_space() -> None:
    assert grid_key((3, 4)) == "3,4"
    assert grid_key([10, 1]) == "10,1"


@pytest.mark.parametrize("cell", [(3, True), ("3", 4), (3.0, 4)])
def test_grid_key_refuses_a_non_int_axis(cell: tuple) -> None:
    with pytest.raises(TypeError, match="grid_key needs an int"):
        grid_key(cell)


def test_parse_key_round_trips_every_key_of_a_wide_grid() -> None:
    assert {grid_key(parse_key(key)) for key in WIDE_GRID} == set(WIDE_GRID)
    assert parse_key("10,1") == (10, 1)


def test_parse_key_refuses_a_non_string() -> None:
    with pytest.raises(TypeError, match="must be a str"):
        parse_key((3, 4))


@pytest.mark.parametrize("key", ["3", "3,4,5", ""])
def test_parse_key_refuses_a_key_that_is_not_two_parts(key: str) -> None:
    with pytest.raises(ValueError, match="not of the form 'row,col'"):
        parse_key(key)


@pytest.mark.parametrize("key", ["a,b", "3,", "x,4"])
def test_parse_key_refuses_a_non_integer_coordinate(key: str) -> None:
    with pytest.raises(ValueError, match="non-integer coordinate"):
        parse_key(key)


@pytest.mark.parametrize("key", ["3, 4", "03,4", "+3,4", " 3,4"])
def test_parse_key_refuses_a_near_miss_that_would_not_round_trip(key: str) -> None:
    """`int()` accepts all four; accepting them would put keys in a field that no
    longer re-render to themselves, which is how a grid stops hashing as it was sent."""
    with pytest.raises(ValueError, match="not canonical"):
        parse_key(key)


def test_parse_smell_grid_indexes_by_cell() -> None:
    assert parse_smell_grid(WIDE_GRID) == {(2, 3): 0.9, (2, 4): 0.6, (10, 1): 0.3}


def test_parse_smell_grid_accepts_the_empty_grid() -> None:
    """`{}` is absence of data, never impossible data -- it must not raise."""
    assert parse_smell_grid({}) == {}


def test_parse_smell_grid_accepts_an_int_intensity() -> None:
    assert parse_smell_grid({"0,0": 1}) == {(0, 0): 1.0}


def test_parse_smell_grid_keeps_out_of_range_values_it_was_sent() -> None:
    """Not our business to refuse: bounds and range are unchecked by the reference peer."""
    assert parse_smell_grid({"99,99": 5.5}) == {(99, 99): 5.5}


@pytest.mark.parametrize("grid", [[("0,0", 0.9)], None, "0,0"])
def test_parse_smell_grid_refuses_a_non_dict(grid: object) -> None:
    with pytest.raises(TypeError, match="must be a dict of 'r,c' -> number"):
        parse_smell_grid(grid)


def test_parse_smell_grid_names_the_bad_key() -> None:
    with pytest.raises(ValueError, match="'3;4'"):
        parse_smell_grid({"2,3": 0.9, "3;4": 0.6})


@pytest.mark.parametrize("value", [True, "0.9", None, [0.9]])
def test_parse_smell_grid_names_the_bad_value(value: object) -> None:
    """`True` is an `int` in Python and is refused anyway -- the kit's own rule."""
    with pytest.raises(ValueError, match="value for '2,3' is not a number"):
        parse_smell_grid({"2,3": value})


def test_canonical_key_order_is_lexicographic_not_numeric() -> None:
    """`"10,1"` sorts BEFORE `"2,3"`; a numeric pre-sort agrees on 7x7 and lies above 10."""
    canonical = json.dumps(WIDE_GRID, sort_keys=True, ensure_ascii=False,
                           separators=(",", ":"))
    assert canonical == '{"10,1":0.3,"2,3":0.9,"2,4":0.6}'
    assert sorted(WIDE_GRID) == ["10,1", "2,3", "2,4"]
