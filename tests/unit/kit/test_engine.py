"""The local half-engine: what this seat may do, what it must absorb, and what ends it.

Three properties here are the ones that cost real league games, so each gets a test of its own:

* **the quota binds the OPPONENT's declarations exactly as it binds our placements** -- the kit
  records absorbing 20 declared barriers against a signed 14 without noticing;
* **a barrier costs the movement** -- the cop forgoes its move on the turn it places one, so a
  barrier followed by anything but STAY is refused here rather than at an opponent's audit;
* **a corner thief needs only two barriers** (rule 47), because off-board neighbours are absent
  rather than open.

``trail`` is a sentinel: the engine holds the scent Trail for the turn loop and never calls it,
so the rules layer stays independent of which scent model the pair locked.
"""

from __future__ import annotations

import pytest

from pursuit.kit.board import STAY, Board, IllegalMove
from pursuit.kit.engine import SubGameEngine
from pursuit.kit.outcome import Outcome, Role

SIZE = 7
MAX_STEPS = 35
THRESHOLD = 35
QUOTA = 14
TRAIL = object()


def engine(role: Role, position, *, barriers_max: int = QUOTA) -> SubGameEngine:
    return SubGameEngine(
        Board(SIZE), role, position, TRAIL,
        max_steps=MAX_STEPS, survival_threshold=THRESHOLD, barriers_max=barriers_max,
    )


def test_a_fresh_engine_starts_empty_and_keeps_its_trail() -> None:
    eng = engine(Role.POLICE, (0, 0))
    assert eng.position == (0, 0) and eng.step == 0
    assert eng.barriers == set() and eng.barriers_placed == 0 and eng.opponent_barriers == 0
    assert eng.rival_scent == {} and eng.trail is TRAIL


def test_the_ceilings_have_no_defaults_and_are_refused_when_malformed() -> None:
    with pytest.raises(TypeError, match="barriers_max"):
        engine(Role.POLICE, (0, 0), barriers_max="14")
    with pytest.raises(ValueError, match="max_steps"):
        SubGameEngine(Board(SIZE), Role.POLICE, (0, 0), TRAIL,
                      max_steps=-1, survival_threshold=THRESHOLD, barriers_max=QUOTA)


def test_a_start_position_off_the_board_is_refused() -> None:
    with pytest.raises(ValueError, match="off a 7x7 board"):
        engine(Role.THIEF, (7, 0))
    with pytest.raises(ValueError, match="referee"):
        engine("referee", (0, 0))


def test_legal_moves_reflect_the_barriers_the_engine_knows() -> None:
    eng = engine(Role.THIEF, (3, 3))
    assert eng.legal_moves() == ["MOVE:N", "MOVE:S", "MOVE:W", "MOVE:E", STAY]
    eng.observe_barrier([2, 3])
    assert eng.legal_moves() == ["MOVE:S", "MOVE:W", "MOVE:E", STAY]


def test_only_the_cop_has_barrier_targets_and_only_inside_the_quota() -> None:
    assert engine(Role.THIEF, (3, 3)).barrier_targets() == []
    cop = engine(Role.POLICE, (3, 3), barriers_max=1)
    assert set(cop.barrier_targets()) == {(3, 3), (2, 3), (4, 3), (3, 2), (3, 4)}
    cop.place_own_barrier((2, 3))
    assert cop.barrier_targets() == []


def test_placing_a_barrier_records_it_against_our_own_quota() -> None:
    cop = engine(Role.POLICE, (3, 3))
    cop.place_own_barrier((3, 4))
    assert cop.barriers == {(3, 4)} and cop.barriers_placed == 1
    assert cop.opponent_barriers == 0


def test_the_thief_may_never_place_a_barrier() -> None:
    with pytest.raises(IllegalMove, match="only the cop places barriers"):
        engine(Role.THIEF, (3, 3)).place_own_barrier((3, 4))


def test_a_barrier_two_steps_away_or_onto_an_existing_one_is_refused() -> None:
    cop = engine(Role.POLICE, (3, 3))
    with pytest.raises(IllegalMove, match="not a legal barrier target"):
        cop.place_own_barrier((3, 5))
    cop.place_own_barrier((3, 4))
    cop.apply_own_move(STAY)
    with pytest.raises(IllegalMove, match="not a legal barrier target"):
        cop.place_own_barrier((3, 4))


def test_a_barrier_costs_the_movement() -> None:
    cop = engine(Role.POLICE, (3, 3))
    cop.place_own_barrier((3, 4))
    with pytest.raises(IllegalMove, match="forgoes movement"):
        cop.apply_own_move("MOVE:N")
    cop.apply_own_move(STAY)
    assert cop.position == (3, 3)
    cop.apply_own_move("MOVE:N")
    assert cop.position == (2, 3)


def test_a_move_off_the_board_or_into_a_barrier_is_refused() -> None:
    thief = engine(Role.THIEF, (0, 0))
    with pytest.raises(IllegalMove, match="is not legal from"):
        thief.apply_own_move("MOVE:N")
    thief.observe_barrier([1, 0])
    with pytest.raises(IllegalMove, match="is not legal from"):
        thief.apply_own_move("MOVE:S")
    thief.apply_own_move("MOVE:E")
    assert thief.position == (0, 1)


def test_a_declared_barrier_is_absorbed_once_and_counted_against_the_opponent() -> None:
    thief = engine(Role.THIEF, (3, 3))
    thief.observe_barrier([1, 1])
    thief.observe_barrier([1, 1])
    thief.observe_barrier(None)
    assert thief.barriers == {(1, 1)} and thief.opponent_barriers == 1


def test_a_declared_barrier_off_the_board_is_refused() -> None:
    with pytest.raises(IllegalMove, match="off the board"):
        engine(Role.THIEF, (3, 3)).observe_barrier([7, 7])


def test_the_signed_quota_binds_the_opponents_declarations_too() -> None:
    thief = engine(Role.THIEF, (3, 3), barriers_max=1)
    thief.observe_barrier([0, 0])
    with pytest.raises(IllegalMove, match="exceeds the signed quota of 1"):
        thief.observe_barrier([0, 1])


def test_an_inbound_grid_replaces_the_rival_field_and_an_empty_one_is_a_no_op() -> None:
    eng = engine(Role.POLICE, (0, 0))
    eng.observe_scent({"3,3": 0.9})
    eng.observe_scent({"2,2": 0.6})
    assert eng.rival_scent == {"2,2": 0.6}
    eng.observe_scent({})
    eng.observe_scent(None)
    assert eng.rival_scent == {"2,2": 0.6}


def test_the_thief_answers_a_claim_honestly_and_the_cop_answers_nothing() -> None:
    assert engine(Role.THIEF, (3, 3)).answer_capture_claim([3, 3]) == {
        "claim": [3, 3], "caught": True}
    assert engine(Role.THIEF, (3, 3)).answer_capture_claim([0, 0])["caught"] is False
    assert engine(Role.POLICE, (0, 0)).answer_capture_claim([0, 0]) is None


def test_rule_46_and_rule_47_are_endings_only_the_thief_sees() -> None:
    walled = engine(Role.THIEF, (3, 3))
    walled.observe_barrier([3, 3])
    assert walled.self_captured() is Outcome.CAPTURE
    cop = engine(Role.POLICE, (0, 0))
    cop.place_own_barrier((0, 0))
    assert cop.self_captured() is None


def test_a_corner_thief_is_captured_by_two_declared_barriers() -> None:
    thief = engine(Role.THIEF, (0, 0))
    thief.observe_barrier([1, 0])
    assert thief.self_captured() is None
    thief.observe_barrier([0, 1])
    assert thief.self_captured() is Outcome.CAPTURE


def test_survival_is_the_thiefs_alone_and_starts_at_the_threshold() -> None:
    thief = engine(Role.THIEF, (3, 3))
    thief.step = THRESHOLD - 1
    assert thief.survived() is False
    thief.step = THRESHOLD
    assert thief.survived() is True
    cop = engine(Role.POLICE, (0, 0))
    cop.step = THRESHOLD
    assert cop.survived() is False


def test_the_state_string_seals_our_own_cell_and_the_barriers_we_know() -> None:
    eng = engine(Role.POLICE, (3, 3))
    eng.place_own_barrier((2, 3))
    eng.apply_own_move(STAY)
    eng.observe_barrier([1, 1])
    assert eng.state_string() == "grid=7x7;self=[3, 3];barriers=[[1, 1], [2, 3]]"
