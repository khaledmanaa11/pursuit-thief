"""The CORE reference scent model `subtractive_chebyshev_v1`, and the `Trail` object.

A verbatim port of the kit's `ref_smell_emit` / `ref_smell_decay` (pinned by
`tests/unit/kit/vectors/pheromone.json`) plus `sparring/rules/scent.py`'s `Trail`,
which composes them into the per-turn `smell_grid`. This module is the ONE import
path for the whole scent layer: the book model and the wire-key helpers live in
sibling modules only because of the 150-line rule, and are re-exported here.

WHAT CROSSES THE WIRE IS THE DECAYED EMISSION. `Trail.full_turn` emits, merges into
the persistent trail BY MAX, then decays the whole trail and drops every cell not
strictly above 0.0. So the first turn at the centre of a 7x7 sends 0.8 / 0.5 / 0.2 --
NOT the raw 0.9 / 0.6 / 0.3 that `smell_emit` alone returns. Both numbers appear in
the kit's fixtures (the raw field is `pheromone.json` emit #0 and the lock doc's
`example.emit_field`; the decayed one is `example.after_one_decay`), and sending the
raw field is the single most likely way to look byte-compatible and not be.

THE TRAIL IS CUMULATIVE AND IT IS OURS. It is the agent's whole surviving trail, not
this turn's 5x5 footprint, so on a long game it is far larger than 25 entries. Each
peer advances only its OWN field, once per message it sends; the rival's field is
RECEIVED, not re-derived, and is replaced wholesale on arrival (no receiver-side
decay) -- the lock doc declares `receiver_side_decay: true` but the reference peer
does not implement it, so relying on it would desynchronise us from a real opponent.

`min_center_intensity` GATES THE WHOLE EMISSION, NOT A CELL. It compares two
configured constants (`emit_intensity` vs `min_center_intensity`), so under the signed
terms (0.9 vs 0.5) it never suppresses anything; a pair that negotiates it above
`emit_intensity` switches emission off entirely and the trail then only decays. It is
not a per-cell threshold and not a filter on the outgoing grid.

Every parameter is injected, never defaulted: the kit's own defaults (5, 0.9, 0.1,
0.5) are App. F fixed values that belong in `config/<role>/kit.json`, not in source.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from pursuit.kit.scent_book import (
    BOOK_KERNEL,
    KERNEL_RADIUS,
    book_full_turn,
    book_kernel_delta,
    book_update,
)
from pursuit.kit.scent_keys import KEY_SEPARATOR, grid_key, parse_key, parse_smell_grid

REFERENCE_MODEL = "subtractive_chebyshev_v1"
BOOK_MODEL = "multiplicative_book_v1"
MODELS = (REFERENCE_MODEL, BOOK_MODEL)

__all__ = (
    "BOOK_KERNEL",
    "BOOK_MODEL",
    "KERNEL_RADIUS",
    "KEY_SEPARATOR",
    "MODELS",
    "REFERENCE_MODEL",
    "Trail",
    "book_full_turn",
    "book_kernel_delta",
    "book_update",
    "grid_key",
    "parse_key",
    "parse_smell_grid",
    "smell_decay",
    "smell_emit",
)


def smell_emit(center: Sequence[int], intensity: float, grid_size: int,
               board_size: int) -> dict[str, float]:
    """Radial emission around *center*: linear falloff over CHEBYSHEV distance.

    `half = grid_size // 2`, `falloff = intensity / (half + 1)`, so the default 5x5 at
    intensity 0.9 falls 0.9 -> 0.6 -> 0.3 per ring. Out-of-board cells are dropped
    entirely -- never clamped to the edge, never folded back -- and a cell whose value
    lands on exactly 0.0 is omitted, so a corner emission is 9 cells, not 25.
    """
    half = grid_size // 2
    falloff = intensity / (half + 1)
    emitted: dict[str, float] = {}
    for dr in range(-half, half + 1):
        for dc in range(-half, half + 1):
            row, col = center[0] + dr, center[1] + dc
            if 0 <= row < board_size and 0 <= col < board_size:
                value = round(max(0.0, intensity - falloff * max(abs(dr), abs(dc))), 3)
                if value > 0.0:
                    emitted[grid_key((row, col))] = value
    return emitted


def smell_decay(values: Mapping[str, float], decay: float) -> dict[str, float]:
    """One step of subtractive decay, floored at 0.0 and rounded to 3 places.

    KEEPS zero entries -- `{"1,1": 0.05}` decays to `{"1,1": 0.0}` and the key survives
    (fixture `decay #1`). Filtering is the caller's job, and `Trail.full_turn` does it
    before the field goes on the wire. This is the one place the pinned function and
    the wire value legitimately differ.
    """
    return {key: round(max(0.0, value - decay), 3) for key, value in values.items()}


class Trail:
    """One agent's own cumulative scent field, in the wire form `{"r,c": intensity}`."""

    def __init__(self, model_name: str, board_size: int, *, field_size: int,
                 emit_intensity: float, decay_per_step: float,
                 min_center_intensity: float) -> None:
        if model_name not in MODELS:
            raise ValueError(f"unknown scent model {model_name!r}; expected one of {MODELS}")
        self.model_name = model_name
        self.board_size = board_size
        self.field_size = field_size
        self.emit_intensity = emit_intensity
        self.decay_per_step = decay_per_step
        self.min_center_intensity = min_center_intensity
        self.field: dict[str, float] = {}

    def full_turn(self, position: tuple[int, int]) -> dict[str, float]:
        """Advance the trail one turn around *position* and return the wire grid.

        Reference model: emit -> merge by max -> decay -> drop everything not above
        0.0. Book model: hand the whole field to `book_full_turn`, which decays and
        deposits in one expression. Called once per message this peer sends, with the
        agent's POST-move cell.
        """
        if self.model_name == BOOK_MODEL:
            self.field = book_full_turn(self.field, position, self.decay_per_step,
                                        self.emit_intensity, self.board_size)
            return self.snapshot()
        if self.emit_intensity >= self.min_center_intensity:
            emitted = smell_emit(position, self.emit_intensity, self.field_size,
                                 self.board_size)
            for key, value in emitted.items():
                if value > self.field.get(key, 0.0):
                    self.field[key] = value
        self.field = {key: value
                      for key, value in smell_decay(self.field, self.decay_per_step).items()
                      if value > 0.0}
        return self.snapshot()

    def snapshot(self) -> dict[str, float]:
        """A copy of what would cross the wire now -- only cells still carrying scent."""
        return dict(self.field)
