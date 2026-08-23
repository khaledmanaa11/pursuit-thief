"""The four ways the kit sub-game ends, and what each one does to the search tree.

Every one of these costs a real league game when the search disagrees with the wire, so each
gets a test of its own:

* **co-location is adjudicated on the COP's action.** A thief that steps onto the cop's cell is
  NOT caught there -- the claim names the cop's cell after its own action -- so it is the cop's
  STAY, one ply later, that captures. A search that marks the thief's step as a capture would
  make the thief flee a cell that is actually safe for a ply.
* **rule 46** -- a barrier dropped on the thief's own cell.
* **rule 47** -- every orthogonal neighbour blocked or off the board. A corner thief needs only
  two barriers, and a thief already sealed captures itself on its own move, because STAY is the
  only action left to it and STAY does not rescue it.
* **survival** -- `step >= survival_threshold` after the thief's OWN move, before the cop's.

Both flags make `.terminal` true, and a terminal position has no children at all: `successors`
returns an empty list and the two seat functions refuse it outright.
"""

from __future__ import annotations

import pytest

from pursuit.strategy.kitgame import (
    COP,
    barrier_placed,
    cop_successors,
    successors,
    thief_successors,
)
from tests.unit.strategy.kit_positions import CENTRE, CORNER, QUOTA, RULES, THRESHOLD, position


def test_a_thief_that_steps_onto_the_cop_is_not_captured_there() -> None:
    kids = thief_successors(position(thief=CENTRE, cop=(3, 4)), RULES)
    onto_the_cop = [k for k in kids if k.thief == (3, 4)]
    assert len(onto_the_cop) == 1
    assert onto_the_cop[0].captured is False
    assert onto_the_cop[0].to_move == COP


def test_the_cop_that_stays_on_the_thief_captures_it() -> None:
    """The other half of co-location: the same cell, adjudicated one ply later."""
    root = position(thief=(3, 4), cop=(3, 4), to_move=COP, step=1)
    caught = [k for k in cop_successors(root, RULES) if k.captured]
    # Two captures, one cell: the STAY (co-location) and the wall on its own cell (rule 46).
    assert [k.cop for k in caught] == [(3, 4), (3, 4)]
    assert [barrier_placed(root, k) for k in caught] == [None, (3, 4)]
    assert all(k.terminal for k in caught)


def test_rule_46_a_barrier_dropped_on_the_thiefs_own_cell_captures() -> None:
    root = position(thief=(3, 4), cop=CENTRE, to_move=COP, barriers_left=1)
    walled = {barrier_placed(root, k): k.captured
              for k in cop_successors(root, RULES) if k.barriers != root.barriers}
    assert walled[(3, 4)] is True
    assert walled[CENTRE] is False


def test_rule_47_the_cops_second_barrier_seals_a_corner_thief() -> None:
    """A corner has two neighbours, not four -- off-board cells are absent, not open."""
    root = position(thief=CORNER, cop=(0, 2), barriers=frozenset({(1, 0)}), to_move=COP,
                    barriers_left=1, step=1)
    walled = {barrier_placed(root, k): k.captured
              for k in cop_successors(root, RULES) if k.barriers != root.barriers}
    assert walled[(0, 1)] is True
    assert walled[(0, 3)] is False


def test_rule_47_a_sealed_thief_captures_itself_on_its_own_move() -> None:
    """Already boxed in, STAY is the only action left and it is not a rescue."""
    root = position(thief=CORNER, cop=CENTRE, barriers=frozenset({(1, 0), (0, 1)}),
                    barriers_left=QUOTA - 2, step=4)
    kids = thief_successors(root, RULES)
    assert [(k.thief, k.captured, k.step) for k in kids] == [(CORNER, True, 5)]
    assert kids[0].survived is False


def test_a_thief_that_completes_the_survival_threshold_has_won() -> None:
    kids = thief_successors(position(step=THRESHOLD - 1), RULES)
    assert all(k.survived and k.step == THRESHOLD for k in kids)
    assert all(not k.captured for k in kids)


def test_a_thief_one_move_short_of_the_threshold_has_not_won_yet() -> None:
    assert all(not k.survived for k in thief_successors(position(step=THRESHOLD - 2), RULES))


def test_either_ending_makes_the_position_terminal_and_childless() -> None:
    for ended in (position(captured=True, step=9), position(survived=True, step=THRESHOLD)):
        assert ended.terminal is True
        assert successors(ended, RULES) == []


def test_neither_seat_function_will_expand_a_finished_position() -> None:
    with pytest.raises(ValueError, match="the game is over"):
        thief_successors(position(captured=True), RULES)
    with pytest.raises(ValueError, match="the game is over"):
        cop_successors(position(survived=True, to_move=COP), RULES)
