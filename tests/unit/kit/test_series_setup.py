"""`kit/series_setup.py` -- the match identity, and the pin that keeps one series to one team.

Two things are asserted here because they are wrong-in-silence rather than wrong-loudly: a uid
DERIVED from the sorted pair (never accepted from the greeting) and a refusal when a second
group answers a series we opened with somebody else.
"""

from __future__ import annotations

import pytest

from pursuit.kit.canonical import game_uid as derive_game_uid
from pursuit.kit.negotiate import Agreed, Refused
from pursuit.kit.outcome import Role
from pursuit.kit.series_seat import our_lock_hashes
from pursuit.kit.tools import Inboxes
from tests.unit.kit.series_fakes import CFG, FIRST, SECOND, LoopClient, greeting, runner

THIRD = "mmm-team"


def seat(tmp_path, *, theirs=SECOND, **kwargs):
    return runner(tmp_path, role=Role.POLICE, ours=FIRST, theirs=theirs,
                  client=LoopClient(), inboxes=Inboxes(), **kwargs)


def agreed_with(group: str) -> Agreed:
    return Agreed(game_id=f"{FIRST}-vs-{group}", game_uid="uid", opponent_group=group,
                  opponent_role="thief", terms=CFG.terms.terms_dict())


def test_the_match_identity_is_derived_as_soon_as_the_opponent_is_known(tmp_path):
    one = seat(tmp_path)
    assert one.game_id == f"{FIRST}-vs-{SECOND}"
    assert one.game_uid == derive_game_uid(CFG.terms.terms_dict(), FIRST, SECOND)


def test_an_unknown_opponent_leaves_the_identity_blank(tmp_path):
    assert seat(tmp_path, theirs=None).game_id == ""


def test_the_budgets_and_lock_hashes_come_off_the_config(tmp_path):
    one = seat(tmp_path)
    assert one.budgets.turn_timeout == CFG.budgets.turn_timeout
    assert one.locks == our_lock_hashes(CFG)


def test_a_pinned_seat_needs_no_opponent_to_know_its_schedule(tmp_path):
    assert seat(tmp_path, theirs=None, num_games=2, fixed_seat=True).schedule() == (1, 2)


def test_adopting_an_accepted_greeting_pins_the_identity(tmp_path):
    one = seat(tmp_path, theirs=None)
    one.adopt(agreed_with(SECOND), 1)
    assert one.opponent_group == SECOND and one.game_id == f"{FIRST}-vs-{SECOND}"


def test_a_second_group_answering_our_series_is_refused(tmp_path):
    """Identical signed terms make a bystander's greeting pass every other check."""
    one = seat(tmp_path)
    with pytest.raises(Refused) as caught:
        one.adopt(agreed_with(THIRD), 3)
    assert caught.value.code == "SPAR-N08" and "DIFFERENT group" in caught.value.message


async def test_resolve_opponent_learns_the_id_from_a_greeting_and_keeps_it(tmp_path):
    one = seat(tmp_path, theirs=None)
    one.inboxes.agreements.put_nowait(greeting())
    assert await one.resolve_opponent() is True
    assert one.opponent_group == SECOND and one.game_uid
    assert one.inboxes.agreements.qsize() == 1, "the greeting still has to be verified"


async def test_resolve_opponent_reports_the_silence_rather_than_guessing(tmp_path):
    """The error case: no greeting, no schedule -- and never an invented opponent."""
    one = seat(tmp_path, theirs=None)
    assert await one.resolve_opponent() is False
    assert one.opponent_group is None
