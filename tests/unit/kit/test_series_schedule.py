"""`kit/series_schedule.py` -- whose sub-game is this, and the file barrier between our seats.

The schedule is the one thing both our processes AND the opponent must agree on without
exchanging it, so the cases below pin the sort: the alphabetically-first group is police in the
odd sub-games, and the two seats of one team therefore partition the series between them.
"""

from __future__ import annotations

import pytest

from pursuit.kit.outcome import Role
from pursuit.kit.report_summary import summary_name
from pursuit.kit.series_schedule import (
    await_previous,
    our_sub_games,
    previous_summary,
    series_dir,
)
from tests.unit.kit.series_fakes import FIRST, SECOND, TickClock

SIX = 6


def schedule(role: Role, ours: str = FIRST, theirs: str | None = SECOND, **kwargs):
    return our_sub_games(our_group=ours, opponent_group=theirs, role_process=role,
                         num_games=SIX, **kwargs)


def test_the_alphabetically_first_group_polices_the_odd_sub_games():
    assert schedule(Role.POLICE) == (1, 3, 5)
    assert schedule(Role.THIEF) == (2, 4, 6)


def test_the_second_group_gets_the_mirror_image_so_the_two_seats_partition_the_series():
    theirs_police = schedule(Role.POLICE, ours=SECOND, theirs=FIRST)
    theirs_thief = schedule(Role.THIEF, ours=SECOND, theirs=FIRST)
    assert theirs_police == (2, 4, 6) and theirs_thief == (1, 3, 5)
    assert sorted(theirs_police + theirs_thief) == list(range(1, SIX + 1))


def test_a_pinned_seat_plays_every_sub_game_without_needing_an_opponent_id():
    assert schedule(Role.POLICE, theirs=None, fixed_seat=True) == tuple(range(1, SIX + 1))


def test_the_schedule_refuses_to_guess_an_unknown_opponent():
    with pytest.raises(ValueError, match="opponent"):
        schedule(Role.POLICE, theirs=None)


def test_the_schedule_refuses_a_series_length_that_is_not_a_positive_int():
    with pytest.raises(TypeError):
        our_sub_games(our_group=FIRST, opponent_group=SECOND, role_process=Role.POLICE,
                      num_games="six")
    with pytest.raises(ValueError):
        our_sub_games(our_group=FIRST, opponent_group=SECOND, role_process=Role.POLICE,
                      num_games=0)


def test_series_dir_is_named_by_the_match_and_refuses_a_blank_one(tmp_path):
    assert series_dir(tmp_path, "a-vs-b").name == "a-vs-b"
    with pytest.raises(ValueError, match="game_id"):
        series_dir(tmp_path, "")


def test_the_first_sub_game_and_an_unknown_match_have_nothing_to_wait_for(tmp_path):
    assert previous_summary(tmp_path, "a-vs-b", 1) is None
    assert previous_summary(tmp_path, "", 3) is None
    assert previous_summary(tmp_path, "a-vs-b", 3).name == summary_name(2)
    with pytest.raises(TypeError):
        previous_summary(tmp_path, "a-vs-b", "3")


async def test_await_previous_returns_at_once_when_there_is_nothing_to_wait_for(tmp_path):
    clock = TickClock()
    assert await await_previous(None, budget=5.0, interval=0.5, clock=clock) is True
    assert clock.now() == 0.0


async def test_await_previous_sees_a_file_that_is_already_there(tmp_path):
    path = tmp_path / summary_name(1)
    path.write_text("{}", encoding="utf-8")
    assert await await_previous(path, budget=5.0, interval=0.5, clock=TickClock()) is True


async def test_await_previous_gives_up_on_our_own_budget_and_says_so(tmp_path):
    """Running out is never a reason to abandon the rest of a series the opponent is playing."""
    lines: list[str] = []
    clock = TickClock()
    got = await await_previous(tmp_path / summary_name(1), budget=2.0, interval=0.5,
                               clock=clock, log=lines.append)
    assert got is False and clock.now() >= 2.0
    assert "opening the handshake anyway" in lines[0]
