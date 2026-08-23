"""The signed kit terms, the signed opening, a view builder, and four stand-in policies.

`test_kit_arena`, `test_kit_policies` and `test_kit_eval` all play the SAME sub-game, so
the terms are stated once here rather than three times. Nothing below is a test constant
invented to make an assertion come out: every value is a leaf of `config/police/kit.json`
`terms`, and each is cited to its row of docs/PARAMETERS.md beside it. `RULES` and the two
openings are module-level because `KitRules`/`KitPosition` are frozen -- no test can hand
the next one a mutated board.

The stand-in policies are scripted, not strategic: they exist so a test can say exactly
what happened on a ply, which a real policy's tie-breaks would obscure.
"""

from __future__ import annotations

import dataclasses

from pursuit.kit.scent import Trail
from pursuit.strategy.kitgame import COP, THIEF, KitRules, opening, successors
from training.kit_arena import KitView

BOARD_SIZE = 7  # Table 13 row 1 (minimum) -- kit.json terms.board_size
THIEF_START = (3, 3)  # Table 13 row 5 -- terms.thief_start, written [row, col]
COP_START = (0, 0)  # Table 13 row 6 -- terms.cop_start
MAX_STEPS = 35  # Table 15 row 3 (minimum) -- terms.max_steps
SURVIVAL_THRESHOLD = 35  # Table 15 row 4 (minimum) -- terms.survival_threshold
BARRIER_QUOTA = 14  # Table 15 row 2 (minimum) -- terms.barriers_max

# The scent terms. All three of Table 16 are FIXED -- the decay model is locked before the
# game starts (rule 23) and any deviation voids the game. `min_center_intensity` is the
# kit's own signed value (sparring/config.py), which has no book row to cite.
SCENT_MODEL = "subtractive_chebyshev_v1"  # kit.json scent_model -- the CORE reference
SMELL_GRID_SIZE = 5  # Table 16 row 3 -- terms.smell_grid_size
EMIT_INTENSITY = 0.9  # Table 16 row 1 -- terms.emit_intensity
DECAY_PER_STEP = 0.1  # Table 16 row 2 -- terms.decay_per_step
MIN_CENTER_INTENSITY = 0.5  # terms.min_center_intensity

# A CONSTRUCTED cell, not a signed start: the thief one step east of the signed cop
# corner, so a single MOVE:E by the cop is a co-location capture on round 1.
CORRIDOR_THIEF = (0, 1)

#: The three ceilings the kit signs, as the arena's physics authority reads them.
RULES = KitRules(board_size=BOARD_SIZE, max_steps=MAX_STEPS,
                 survival_threshold=SURVIVAL_THRESHOLD)

#: The signed opening: thief at the centre, cop in the corner, full quota, thief to move.
START = opening(RULES, thief_start=THIEF_START, cop_start=COP_START, quota=BARRIER_QUOTA)

#: The same opening with the thief moved next to the cop, for a scripted capture.
CORRIDOR = opening(RULES, thief_start=CORRIDOR_THIEF, cop_start=COP_START,
                   quota=BARRIER_QUOTA)


def trail_factory() -> Trail:
    """A fresh `Trail` on the signed terms. One of these per seat per game."""
    return Trail(SCENT_MODEL, BOARD_SIZE, field_size=SMELL_GRID_SIZE,
                 emit_intensity=EMIT_INTENSITY, decay_per_step=DECAY_PER_STEP,
                 min_center_intensity=MIN_CENTER_INTENSITY)


def own_cell(pos, seat):
    """The cell `seat` occupies in `pos`."""
    return pos.thief if seat == THIEF else pos.cop


def view_of(pos, *, smell=None, legal=None) -> KitView:
    """The `KitView` the arena would hand a policy at `pos`.

    `legal` defaults to the real successors, so a test that overrides it is deliberately
    lying to the policy about what it was offered -- which is how the no-action case is
    reached without contriving a board that produces one.
    """
    return KitView(pos=pos, rules=RULES, rival_smell=smell or {},
                   legal=tuple(successors(pos, RULES)) if legal is None else legal)


class StayPolicy:
    """Returns the offered child in which its own seat neither moved nor walled."""

    name = "stay"

    def decide(self, view, rng):
        return next(child for child in view.legal
                    if child.barriers == view.pos.barriers
                    and own_cell(child, view.seat) == own_cell(view.pos, view.seat))


class SpyPolicy(StayPolicy):
    """A `StayPolicy` that keeps every view it was handed, in order."""

    name = "spy"

    def __init__(self):
        self.views = []

    def decide(self, view, rng):
        self.views.append(view)
        return super().decide(view, rng)


class CopStepPolicy:
    """A scripted cop that walks onto one named cell."""

    name = "cop_step"

    def __init__(self, cell):
        self.cell = cell

    def decide(self, view, rng):
        return next(child for child in view.legal
                    if child.barriers == view.pos.barriers and child.cop == self.cell)


class CheatPolicy:
    """Hands back a jump the arena never offered -- the kit's `IllegalMove`, our side."""

    name = "cheat"

    def decide(self, view, rng):
        return dataclasses.replace(view.pos, thief=(BOARD_SIZE - 1, BOARD_SIZE - 1),
                                   step=view.pos.step + 1, to_move=COP)
