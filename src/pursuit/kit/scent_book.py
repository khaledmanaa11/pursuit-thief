"""The PROMOTED book scent model `multiplicative_book_v1` (kit fact sheet B section 2).

A verbatim port of `verify_vectors.py`'s `ref_book_kernel_delta` / `ref_book_update` /
`ref_book_full_turn`, pinned by `tests/unit/kit/vectors/scent_book_v3.json`. It is
selectable through `Trail` but it is NOT our default: the league plays the CORE
`subtractive_chebyshev_v1` on the wire (KIT-CONTRACTS section 5).

THE KERNEL IS A PRINTED TABLE, NOT A FITTED CURVE. Book v3.0.0 figure 4 prints these
25 values. They ARE reproducible by a radial Gaussian, but the sigma-squared window
that reproduces them under round-to-2dp, [1.3178, 1.3327], is DISJOINT from the window
that works under truncation, [1.3436, 1.3538] -- so two teams each fitting in good
faith get different fields and neither can tell. The table is the only thing both can
land on, so it is transcribed here as a constant rather than computed. Same reason
`KERNEL_RADIUS` is a property of that printed 5x5 table and not a tunable.

EVALUATION ORDER IS LOAD-BEARING. The model rounds NOTHING, so the algebraically
identical `tau - rho * tau + delta` differs from `(1 - rho) * tau + delta` in the last
bit for many inputs (the fixture's `ordering_probe` pins three). Each side recomputes
the rival's field rather than receiving it, so a last-bit difference is a real
disagreement. Write the sum exactly as it stands, and clamp AFTER it, lower first.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from pursuit.kit.scent_keys import grid_key, parse_key

#: Book v3.0.0 figure 4, transcribed verbatim; `vectors/scent_book_v3.json -> kernel`.
BOOK_KERNEL = (
    (0.04, 0.14, 0.20, 0.14, 0.04),
    (0.14, 0.42, 0.62, 0.42, 0.14),
    (0.20, 0.62, 0.90, 0.62, 0.20),
    (0.14, 0.42, 0.62, 0.42, 0.14),
    (0.04, 0.14, 0.20, 0.14, 0.04),
)
#: Half-width of the printed table above -- structural, not a configurable field size.
KERNEL_RADIUS = 2


def book_kernel_delta(dr: int, dc: int) -> float:
    """The deposit at offset `(dr, dc)` from the emitter -- a verbatim table lookup.

    The out-of-table guard is load-bearing: a cell that still carries trail from an
    earlier turn but now sits outside the 5x5 footprint takes delta 0.0 and decays,
    rather than being dropped or frozen.
    """
    if abs(dr) > KERNEL_RADIUS or abs(dc) > KERNEL_RADIUS:
        return 0.0
    return BOOK_KERNEL[dr + KERNEL_RADIUS][dc + KERNEL_RADIUS]


def book_update(tau: float, delta: float, rho: float, center_intensity: float) -> float:
    """One cell, one full turn: `clamp((1 - rho) * tau + delta, 0, center_intensity)`.

    The upper clamp is not in the book's printed formula, which shows only `max(0, .)`;
    it comes from the book's own statement that tau is continuous in [0, 0.9]. Without
    it a saturated cell that decays and takes an adjacent deposit reaches 1.43.
    """
    return min(max(0.0, (1 - rho) * tau + delta), center_intensity)


def book_full_turn(field: Mapping[str, float], center: Sequence[int], rho: float,
                   center_intensity: float, board_size: int) -> dict[str, float]:
    """One full turn of one agent's OWN trail: decay everything, deposit, clamp.

    Decay and deposit are a single expression, so the decay applies to the pre-existing
    field only -- decay-then-deposit, the reverse of the reference model's order. The
    cell set is the existing keys UNION the in-bounds kernel footprint; board clipping
    applies only to the newly added footprint. Cells not strictly above 0.0 are dropped.

    Insertion order is numeric `(row, col)`. That cannot change a canonical hash (which
    re-sorts lexicographically), but it is what the committed fixture shows, so the
    port keeps it and a fixture comparison stays a comparison of values only.
    """
    cells = set(field) | {
        grid_key((center[0] + dr, center[1] + dc))
        for dr in range(-KERNEL_RADIUS, KERNEL_RADIUS + 1)
        for dc in range(-KERNEL_RADIUS, KERNEL_RADIUS + 1)
        if 0 <= center[0] + dr < board_size and 0 <= center[1] + dc < board_size
    }
    advanced: dict[str, float] = {}
    for key in sorted(cells, key=parse_key):
        row, col = parse_key(key)
        value = book_update(field.get(key, 0.0),
                            book_kernel_delta(row - center[0], col - center[1]),
                            rho, center_intensity)
        if value > 0.0:
            advanced[key] = value
    return advanced
