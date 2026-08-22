"""Board geometry: the physics both peers police on each other's behalf.

Every expectation here is transcribed from the kit's ``sparring/rules/board.py`` and fact sheet
D §1 -- notably the two that a re-derivation gets wrong:

* **``MOVE:N`` decreases the row.** Row grows southward. A board that reads N as +1 passes every
  self-play test it writes and desyncs against a real opponent on move one.
* **STAY is always legal and always last.** The order is not cosmetic: it is what makes a seeded
  policy reproduce, and it is what makes "no legal move" a question about ``boxed_in`` rather
  than about ``legal_moves``, which never returns an empty list.
"""

from __future__ import annotations

import pytest

from pursuit.kit.board import (
    MOVE_DELTA,
    ORTHOGONAL,
    STAY,
    TOKENS,
    Board,
    IllegalMove,
)

SIZE = 7
CENTRE = (3, 3)


def test_north_decreases_the_row_and_east_increases_the_column() -> None:
    assert MOVE_DELTA["MOVE:N"] == (-1, 0)
    assert MOVE_DELTA["MOVE:S"] == (1, 0)
    assert MOVE_DELTA["MOVE:W"] == (0, -1)
    assert MOVE_DELTA["MOVE:E"] == (0, 1)
    assert MOVE_DELTA[STAY] == (0, 0)


def test_the_five_tokens_are_the_four_moves_then_stay() -> None:
    assert (*ORTHOGONAL, STAY) == TOKENS
    assert set(TOKENS) == set(MOVE_DELTA)


def test_a_board_must_have_cells() -> None:
    with pytest.raises(ValueError, match="positive"):
        Board(0)
    with pytest.raises(TypeError, match="int"):
        Board("7")


def test_in_bounds_accepts_the_corners_and_refuses_what_is_outside() -> None:
    board = Board(SIZE)
    assert board.in_bounds((0, 0)) and board.in_bounds((SIZE - 1, SIZE - 1))
    assert not board.in_bounds((-1, 0))
    assert not board.in_bounds((0, SIZE))


def test_apply_displaces_by_the_tokens_delta() -> None:
    board = Board(SIZE)
    assert board.apply(CENTRE, "MOVE:N") == (2, 3)
    assert board.apply(CENTRE, "MOVE:E") == (3, 4)
    assert board.apply(CENTRE, STAY) == CENTRE


def test_apply_refuses_a_token_the_wire_does_not_define() -> None:
    """There is no diagonal to name -- App. F fixes the move set permanently."""
    with pytest.raises(IllegalMove, match="unknown move token"):
        Board(SIZE).apply(CENTRE, "MOVE:NE")


def test_apply_may_leave_the_board_because_bounds_are_legal_moves_business() -> None:
    """`apply` is pure geometry; a cell off the grid is refused by `legal_moves`, not here."""
    assert Board(SIZE).apply((0, 0), "MOVE:N") == (-1, 0)
    assert STAY in Board(SIZE).legal_moves((0, 0), [])
    assert "MOVE:N" not in Board(SIZE).legal_moves((0, 0), [])


def test_neighbours_are_orthogonal_and_never_leave_the_board() -> None:
    board = Board(SIZE)
    assert sorted(board.neighbours(CENTRE)) == [(2, 3), (3, 2), (3, 4), (4, 3)]
    assert sorted(board.neighbours((0, 0))) == [(0, 1), (1, 0)]


def test_stay_is_always_legal_and_always_last() -> None:
    board = Board(SIZE)
    walled = board.legal_moves(CENTRE, [(2, 3), (4, 3), (3, 2), (3, 4)])
    assert walled == [STAY]
    assert board.legal_moves(CENTRE, [])[-1] == STAY


def test_legal_moves_drops_the_barriered_and_the_off_board_directions() -> None:
    board = Board(SIZE)
    assert board.legal_moves(CENTRE, [(2, 3)]) == ["MOVE:S", "MOVE:W", "MOVE:E", STAY]
    assert board.legal_moves((0, 0), []) == ["MOVE:S", "MOVE:E", STAY]


def test_a_thief_with_one_open_neighbour_is_not_boxed_in() -> None:
    board = Board(SIZE)
    assert board.boxed_in(CENTRE, [(2, 3), (4, 3), (3, 2)]) is False
    assert board.boxed_in(CENTRE, [(2, 3), (4, 3), (3, 2), (3, 4)]) is True


def test_a_corner_thief_needs_only_two_barriers() -> None:
    """`neighbours` already excludes the off-board cells, so a corner has only two to close."""
    assert Board(SIZE).boxed_in((0, 0), [(1, 0), (0, 1)]) is True


def test_barrier_targets_are_the_cops_own_cell_plus_the_orthogonal_ones() -> None:
    got = Board(SIZE).barrier_targets(CENTRE, [])
    assert set(got) == {(3, 3), (2, 3), (4, 3), (3, 2), (3, 4)}


def test_barrier_targets_exclude_existing_barriers_and_the_edge() -> None:
    board = Board(SIZE)
    assert set(board.barrier_targets(CENTRE, [(2, 3)])) == {(3, 3), (4, 3), (3, 2), (3, 4)}
    assert set(board.barrier_targets((0, 0), [])) == {(0, 0), (1, 0), (0, 1)}


def test_barrier_targets_of_a_fully_walled_cop_is_only_its_own_cell() -> None:
    board = Board(SIZE)
    walls = [(2, 3), (4, 3), (3, 2), (3, 4)]
    assert board.barrier_targets(CENTRE, walls) == [CENTRE]
    assert board.barrier_targets(CENTRE, [*walls, CENTRE]) == []
