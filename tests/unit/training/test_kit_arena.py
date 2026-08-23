"""training/kit_arena.py: the arena is the PHYSICS AUTHORITY, and its record is honest.

What this file proves. A game runs thief-first and strictly alternating, and every
position in the record is a real successor of the one before it -- so the record can be
replayed against `strategy/kitgame` and cannot have skipped or invented a ply. Both
endings the kit knows are labelled from the position, never from the loop: survival when
the thief completes the threshold move, capture when the cop's action lands on it. Each
seat is handed the RIVAL's transmitted smell grid -- nothing at all before the rival has
acted, and the DECAYED emission once it has, never the raw field.

The refusals matter as much as the plays. A start that is already over, or that has the
cop to move, is a ValueError rather than a game that quietly begins in the wrong place;
and a policy handing back a position it was never offered is an `IllegalChoiceError`,
the way the kit engine raises `IllegalMove`, rather than a move silently applied.
"""

from __future__ import annotations

import dataclasses
from types import SimpleNamespace

import pytest

from pursuit.strategy.kitgame import COP, THIEF, successors
from tests.unit.training.kit_fixtures import (
    BOARD_SIZE,
    CORRIDOR,
    CORRIDOR_THIEF,
    DECAY_PER_STEP,
    EMIT_INTENSITY,
    MIN_CENTER_INTENSITY,
    RULES,
    SCENT_MODEL,
    SMELL_GRID_SIZE,
    START,
    THIEF_START,
    CheatPolicy,
    CopStepPolicy,
    SpyPolicy,
    StayPolicy,
    trail_factory,
)
from training.kit_arena import (
    CAPTURE,
    SURVIVAL,
    IllegalChoiceError,
    KitRecord,
    KitView,
    play_kit_game,
    seat_rng,
    trail_factory_from,
)

SEED = 7

#: The kit terms `trail_factory_from` reads, as an object with just those five leaves.
TERMS = SimpleNamespace(board_size=BOARD_SIZE, smell_grid_size=SMELL_GRID_SIZE,
                        emit_intensity=EMIT_INTENSITY, decay_per_step=DECAY_PER_STEP,
                        min_center_intensity=MIN_CENTER_INTENSITY)


def _stay_game():
    return play_kit_game(StayPolicy(), StayPolicy(), RULES, START, seed=SEED,
                         trail_factory=trail_factory)


def test_seat_rng_repeats_for_the_same_seed_and_seat():
    assert seat_rng(SEED, THIEF).random() == seat_rng(SEED, THIEF).random()


def test_seat_rng_gives_the_two_seats_streams_that_cannot_collide():
    assert seat_rng(SEED, THIEF).random() != seat_rng(SEED, COP).random()


def test_seat_rng_does_not_validate_the_seat_name():
    """The error case there ISN'T: any string is a stream key, so a typo silently becomes
    a third independent stream rather than raising. Pinned so the day it starts
    validating is a deliberate change, not a surprise."""
    assert seat_rng(SEED, "thieff").random() != seat_rng(SEED, THIEF).random()


def test_kit_view_reports_the_seat_on_move():
    view = KitView(pos=START, legal=(), rival_smell={}, rules=RULES)
    assert view.seat == START.to_move == THIEF


def test_kit_view_cannot_be_rewritten_by_the_policy_it_is_handed_to():
    view = KitView(pos=START, legal=(), rival_smell={}, rules=RULES)
    with pytest.raises(dataclasses.FrozenInstanceError):
        view.pos = START


def test_kit_record_captured_follows_the_outcome():
    assert KitRecord(outcome=CAPTURE, rounds=1, positions=()).captured is True
    assert KitRecord(outcome=SURVIVAL, rounds=1, positions=()).captured is False


def test_two_staying_policies_survive_to_the_signed_threshold():
    """The cop opens in the corner and never leaves it, so it never reaches the centre."""
    record = _stay_game()
    assert (record.outcome, record.captured) == (SURVIVAL, False)
    assert record.rounds == RULES.survival_threshold


def test_the_record_opens_at_the_start_and_closes_on_the_final_step():
    record = _stay_game()
    assert record.positions[0] is START
    assert record.rounds == record.positions[-1].step
    assert record.positions[-1].terminal is True


def test_the_seats_alternate_with_the_thief_first():
    record = _stay_game()
    seats = [pos.to_move for pos in record.positions]
    assert seats == [THIEF if index % 2 == 0 else COP for index in range(len(seats))]


def test_every_position_is_a_legal_successor_of_the_one_before_it():
    record = _stay_game()
    for parent, child in zip(record.positions, record.positions[1:], strict=False):
        assert child in successors(parent, RULES)


def test_a_cop_stepping_onto_a_staying_thief_is_a_capture():
    record = play_kit_game(StayPolicy(), CopStepPolicy(CORRIDOR_THIEF), RULES, CORRIDOR,
                           seed=SEED, trail_factory=trail_factory)
    assert (record.outcome, record.captured, record.rounds) == (CAPTURE, True, 1)
    assert record.positions[-1].cop == record.positions[-1].thief == CORRIDOR_THIEF


def test_the_thief_sees_no_rival_smell_on_its_first_decision():
    thief = SpyPolicy()
    play_kit_game(thief, StayPolicy(), RULES, START, seed=SEED, trail_factory=trail_factory)
    assert thief.views[0].rival_smell == {}


def test_the_cop_sees_the_thiefs_decayed_emission_on_its_first_decision():
    """0.9 emitted at the source, minus one 0.1 decay step -- NOT the raw 0.9 field."""
    cop = SpyPolicy()
    play_kit_game(StayPolicy(), cop, RULES, START, seed=SEED, trail_factory=trail_factory)
    smell = cop.views[0].rival_smell
    assert max(smell, key=smell.get) == THIEF_START
    assert smell[THIEF_START] == pytest.approx(EMIT_INTENSITY - DECAY_PER_STEP)


def test_play_kit_game_refuses_a_start_that_is_already_over():
    over = dataclasses.replace(START, survived=True)
    with pytest.raises(ValueError, match="live position with the thief to move"):
        play_kit_game(StayPolicy(), StayPolicy(), RULES, over, seed=SEED,
                      trail_factory=trail_factory)


def test_play_kit_game_refuses_a_start_with_the_cop_to_move():
    with pytest.raises(ValueError, match="live position with the thief to move"):
        play_kit_game(StayPolicy(), StayPolicy(), RULES, dataclasses.replace(START, to_move=COP),
                      seed=SEED, trail_factory=trail_factory)


def test_a_policy_that_returns_a_position_it_was_never_offered_is_caught():
    with pytest.raises(IllegalChoiceError, match="not a legal successor at step 0"):
        play_kit_game(CheatPolicy(), StayPolicy(), RULES, START, seed=SEED,
                      trail_factory=trail_factory)


def test_trail_factory_from_builds_a_fresh_trail_on_the_signed_terms():
    build = trail_factory_from(TERMS, SCENT_MODEL)
    first, second = build(), build()
    assert first is not second
    assert first.snapshot() == {}
    assert (first.model_name, first.board_size, first.field_size) == (
        SCENT_MODEL, BOARD_SIZE, SMELL_GRID_SIZE)
    assert (first.emit_intensity, first.decay_per_step, first.min_center_intensity) == (
        EMIT_INTENSITY, DECAY_PER_STEP, MIN_CENTER_INTENSITY)


def test_trail_factory_from_rejects_an_unknown_scent_model():
    """The factory is lazy: the refusal arrives when a trail is built, not when it is asked for."""
    build = trail_factory_from(TERMS, "no_such_model_v9")
    with pytest.raises(ValueError, match="unknown scent model"):
        build()
