"""What one legal action reaches in the kit's sequential game -- order, shape, and guards.

The two successor functions are the single statement of the physics every search expands, so
a disagreement between them and the wire has exactly one place to hide. This file pins the
properties a wrong expansion would break silently: the thief moves FIRST and is the only seat
that advances `step`; the cop answers on the same step and spends a barrier INSTEAD of moving;
`barrier_placed` names the one cell an action walled; and either successor function refuses a
position belonging to the other seat rather than expanding it anyway.

The four endings are proved next door in `test_kitgame_endings.py`.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from pursuit.kit.board import Board
from pursuit.strategy.kitgame import (
    COP,
    THIEF,
    KitRules,
    barrier_placed,
    cop_successors,
    free_neighbours,
    opening,
    successors,
    thief_successors,
)
from tests.unit.strategy.kit_positions import (
    CENTRE,
    CORNER,
    MAX_STEPS,
    QUOTA,
    RULES,
    SIZE,
    THRESHOLD,
    position,
)

#: N, S, W, E, STAY around the centre -- `board.legal_moves`' fixed order, which is what
#: makes a seeded run reproduce. Both seats read the same list.
AROUND_CENTRE = [(2, 3), (4, 3), (3, 2), (3, 4), CENTRE]


def test_kitrules_carries_the_three_signed_ceilings() -> None:
    assert RULES.board_size == SIZE
    assert RULES.max_steps == MAX_STEPS
    assert RULES.survival_threshold == THRESHOLD


def test_kitrules_refuses_a_ceiling_that_is_not_a_positive_int() -> None:
    """Including `True`, which `isinstance(x, int)` alone would wave through."""
    with pytest.raises(ValueError, match="board_size"):
        KitRules(board_size=0, max_steps=MAX_STEPS, survival_threshold=THRESHOLD)
    with pytest.raises(ValueError, match="max_steps"):
        KitRules(board_size=SIZE, max_steps=-1, survival_threshold=THRESHOLD)
    with pytest.raises(ValueError, match="survival_threshold"):
        KitRules(board_size=SIZE, max_steps=MAX_STEPS, survival_threshold=True)


def test_a_fresh_position_is_live_and_owned_by_the_thief() -> None:
    pos = position()
    assert (pos.to_move, pos.step) == (THIEF, 0)
    assert not pos.captured and not pos.survived and not pos.terminal


def test_a_position_refuses_a_seat_that_plays_no_part_or_a_negative_quota() -> None:
    with pytest.raises(ValueError, match="to_move"):
        position(to_move="referee")
    with pytest.raises(ValueError, match="barriers_left"):
        position(barriers_left=-1)


def test_free_neighbours_drops_the_walls_and_the_cells_off_the_board() -> None:
    board = Board(SIZE)
    assert free_neighbours(board, CENTRE, frozenset({(2, 3)})) == [(4, 3), (3, 2), (3, 4)]
    assert free_neighbours(board, CORNER, frozenset()) == [(1, 0), (0, 1)]
    assert free_neighbours(board, CORNER, frozenset({(1, 0), (0, 1)})) == []


def test_opening_hands_the_first_move_to_the_thief_on_an_empty_board() -> None:
    pos = opening(RULES, thief_start=CENTRE, cop_start=CORNER, quota=QUOTA)
    assert (pos.to_move, pos.step) == (THIEF, 0)
    assert (pos.thief, pos.cop) == (CENTRE, CORNER)
    assert pos.barriers == frozenset() and pos.barriers_left == QUOTA


def test_opening_refuses_a_start_off_the_board_or_two_seats_on_one_cell() -> None:
    """A cop that opens on the thief has captured it before either moved."""
    with pytest.raises(ValueError, match="off a 7x7 board"):
        opening(RULES, thief_start=(SIZE, 0), cop_start=CORNER, quota=QUOTA)
    with pytest.raises(ValueError, match="cop_start"):
        opening(RULES, thief_start=CENTRE, cop_start=(-1, 0), quota=QUOTA)
    with pytest.raises(ValueError, match="both seats start on"):
        opening(RULES, thief_start=CENTRE, cop_start=CENTRE, quota=QUOTA)


def test_thief_successors_are_the_five_kit_moves_with_stay_last() -> None:
    assert [k.thief for k in thief_successors(position(), RULES)] == AROUND_CENTRE


def test_a_thief_move_hands_the_turn_over_and_counts_exactly_one_step() -> None:
    kids = thief_successors(position(step=6), RULES)
    assert {k.to_move for k in kids} == {COP}
    assert {k.step for k in kids} == {7}


def test_thief_successors_refuse_a_position_the_cop_owns() -> None:
    with pytest.raises(ValueError, match="not the thief's move"):
        thief_successors(position(to_move=COP), RULES)


def test_a_cop_action_hands_the_turn_back_without_counting_a_step() -> None:
    kids = cop_successors(position(cop=CENTRE, thief=(6, 6), to_move=COP, step=6), RULES)
    assert {k.to_move for k in kids} == {THIEF}
    assert {k.step for k in kids} == {6}


def test_a_cop_out_of_quota_gets_move_children_only() -> None:
    root = position(cop=CENTRE, thief=(6, 6), to_move=COP, barriers_left=0)
    kids = cop_successors(root, RULES)
    assert [k.cop for k in kids] == AROUND_CENTRE
    assert all(k.barriers == frozenset() for k in kids)


def test_cop_barrier_children_wall_its_own_cell_or_a_free_neighbour_and_cost_one() -> None:
    """A barrier is placed INSTEAD of moving, so the cop's cell is unchanged on those children."""
    root = position(cop=CENTRE, thief=(6, 6), to_move=COP, barriers_left=2)
    walled = [k for k in cop_successors(root, RULES) if k.barriers != root.barriers]
    assert {barrier_placed(root, k) for k in walled} == set(AROUND_CENTRE)
    assert {k.cop for k in walled} == {CENTRE}
    assert {k.barriers_left for k in walled} == {1}


def test_cop_successors_refuse_a_position_the_thief_owns() -> None:
    with pytest.raises(ValueError, match="not the cop's move"):
        cop_successors(position(), RULES)


def test_barrier_placed_names_the_new_wall_and_is_none_after_a_plain_move() -> None:
    root = position(cop=CENTRE, thief=(6, 6), to_move=COP, barriers_left=1)
    kids = cop_successors(root, RULES)
    assert [barrier_placed(root, k) for k in kids[:5]] == [None] * 5
    assert all(barrier_placed(root, k) in set(AROUND_CENTRE) for k in kids[5:])


def test_barrier_placed_refuses_two_walls_appearing_in_one_action() -> None:
    root = position(to_move=COP)
    with pytest.raises(ValueError, match="2 barriers appeared"):
        barrier_placed(root, replace(root, barriers=frozenset({(1, 1), (2, 2)})))


def test_successors_dispatch_on_whichever_seat_is_to_move() -> None:
    thief_root, cop_root = position(), position(to_move=COP)
    assert successors(thief_root, RULES) == thief_successors(thief_root, RULES)
    assert successors(cop_root, RULES) == cop_successors(cop_root, RULES)
