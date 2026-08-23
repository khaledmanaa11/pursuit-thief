"""Shared scaffolding for the kit-search tests: the signed ceilings and a position factory.

Extracted rather than repeated in five modules (CLAUDE.md Table 5, "no duplication"). Nothing
here is a fixture in the pytest sense -- it is the board the whole kit sub-game is played on,
and every number in it is a signed term rather than a test's invention.
"""

from __future__ import annotations

from pursuit.strategy.kitgame import THIEF, KitPosition, KitRules

# The ONLY numbers these tests may name, all from docs/PARAMETERS.md: Table 13 row 1
# (board 7x7), rows 5-6 (thief opens on the centre (3,3), cop on the corner (0,0)), and
# Table 15 rows 2-4 (barrier quota 14, move ceiling 35, survival threshold 35).
SIZE = 7
MAX_STEPS = 35
THRESHOLD = 35
QUOTA = 14
CENTRE = (3, 3)
CORNER = (0, 0)

RULES = KitRules(board_size=SIZE, max_steps=MAX_STEPS, survival_threshold=THRESHOLD)


def position(**overrides) -> KitPosition:
    """A live, thief-to-move position on the signed opening, with any field overridden."""
    fields = {
        "thief": CENTRE,
        "cop": CORNER,
        "barriers": frozenset(),
        "barriers_left": QUOTA,
        "step": 0,
        "to_move": THIEF,
    }
    return KitPosition(**{**fields, **overrides})
