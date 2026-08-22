"""The `smell_grid` wire format: `{"r,c": intensity}`, absolute board coordinates.

Its own module because BOTH registered scent models need it -- `scent.py` for the
subtractive reference field and `scent_book.py` for the multiplicative book field --
and importing either model from the other would be an import cycle. `scent.py`
re-exports every name here, so callers have ONE import path.

THE KEY IS A STRING AND SORTS AS ONE. Canonical JSON sorts object keys
lexicographically, so `"10,1"` precedes `"2,3"` (kit fact sheet B section 5.1;
`vectors/smell_binding.json` digest #0 pins the digest that follows from it). An
implementation that pre-sorts its grid numerically agrees with the kit on every board
narrower than eleven and silently disagrees on every board wider than ten -- which is
exactly why nothing in this package re-derives the format inline.

WHAT `parse_smell_grid` REFUSES, AND WHAT IT DELIBERATELY DOES NOT. It refuses a key
that is not the canonical `"row,col"` form and a value that is not a real number
(bool is not a number here -- the kit's own turn validator excludes it explicitly).
It does NOT check board bounds or the value range: the kit's receiver does not either
(fact sheet B section 5.6), and pre-judging a foreign peer's field would refuse a
legal game over a convention we were never promised.
"""

from __future__ import annotations

from collections.abc import Sequence

KEY_SEPARATOR = ","


def grid_key(cell: Sequence[int]) -> str:
    """Render a `(row, col)` cell as the wire key `"row,col"` -- no space, row first."""
    row, col = cell
    for name, axis in (("row", row), ("col", col)):
        if isinstance(axis, bool) or not isinstance(axis, int):
            raise TypeError(f"grid_key needs an int {name}, got {type(axis).__name__}: {axis!r}")
    return f"{row}{KEY_SEPARATOR}{col}"


def parse_key(key: str) -> tuple[int, int]:
    """Read a wire key back into `(row, col)`.

    Strict on purpose: the parsed cell must re-render to the identical key, so
    `"3, 4"`, `"+3,4"` and `"03,4"` are refused rather than silently accepted into a
    field whose keys would then no longer round-trip through `grid_key`.
    """
    if not isinstance(key, str):
        raise TypeError(f"smell_grid key must be a str, got {type(key).__name__}: {key!r}")
    parts = key.split(KEY_SEPARATOR)
    if len(parts) != 2:
        raise ValueError(f"smell_grid key {key!r} is not of the form 'row,col'")
    try:
        cell = (int(parts[0]), int(parts[1]))
    except ValueError as exc:
        raise ValueError(f"smell_grid key {key!r} has a non-integer coordinate") from exc
    if grid_key(cell) != key:
        raise ValueError(f"smell_grid key {key!r} is not canonical; expected {grid_key(cell)!r}")
    return cell


def parse_smell_grid(grid: dict) -> dict[tuple[int, int], float]:
    """Validate an inbound `smell_grid` and index it by cell instead of by string.

    The belief layer wants `(row, col)` tuples; the wire carries strings. This is the
    one place the conversion happens, and it fails loud, naming the offending key or
    value, rather than dropping an entry a peer meant us to read.
    """
    if not isinstance(grid, dict):
        raise TypeError(f"smell_grid must be a dict of 'r,c' -> number, got {type(grid).__name__}")
    parsed: dict[tuple[int, int], float] = {}
    for key, value in grid.items():
        cell = parse_key(key)
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise ValueError(f"smell_grid value for {key!r} is not a number: {value!r}")
        parsed[cell] = float(value)
    return parsed
