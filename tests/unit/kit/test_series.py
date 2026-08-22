"""Two seats, one loop, a whole series -- the flagship test of the kit runner.

Both runners are real `SeriesRunner`s driving real `SubGamePeer`s over a `LoopClient` that
delivers straight into the other seat's `Inboxes`. Nothing is stubbed between the greeting and
the audit, so what these cases assert is the thing a league day depends on: that two
independent processes, told only each other's group id, reach the SAME `game_uid`, play the
sub-games their schedule gives them, exchange reveals in both directions, and settle.

The cop's walk is scripted (`CHASE`) so the ending under test is the one named, not whatever a
strategy happened to produce.
"""

from __future__ import annotations

import asyncio
import json

from pursuit.kit.outcome import Outcome, Role
from pursuit.kit.report_summary import SUMMARY_KEYS, summary_name
from tests.unit.kit.series_fakes import FIRST, SECOND, pair
from tests.unit.kit.turn_fakes import patch_plan

SOUTH, EAST = "MOVE:S", "MOVE:E"
#: `cop_start` to `thief_start`: co-location, which the thief must answer honestly.
CHASE = [SOUTH, SOUTH, SOUTH, EAST, EAST, EAST]


async def play(tmp_path, monkeypatch, **kwargs):
    """Run both seats concurrently and hand back `(police, thief, reports)`."""
    patch_plan(monkeypatch)
    police, thief = pair(tmp_path, **kwargs)
    reports = await asyncio.gather(police.run(), thief.run())
    return police, thief, reports


async def test_both_seats_settle_one_sub_game_and_agree_on_the_match_identity(
        tmp_path, monkeypatch):
    _police, _thief, (ours, theirs) = await play(tmp_path, monkeypatch, moves=CHASE)
    assert ours.settled and theirs.settled
    assert ours.game_uid == theirs.game_uid, "one match, one uid -- or both teams score zero"
    assert ours.game_id == theirs.game_id == f"{FIRST}-vs-{SECOND}"
    assert [s["outcome"] for s in ours.summaries] == [Outcome.CAPTURE.value]


async def test_each_seat_plays_only_the_sub_games_its_schedule_gives_it(tmp_path, monkeypatch):
    police, thief, _ = await play(tmp_path, monkeypatch, moves=CHASE)
    assert police.schedule() == (1,) and thief.schedule() == (1,)
    assert police.role_process is Role.POLICE and thief.role_process is Role.THIEF


async def test_the_audit_is_exchanged_and_verified_in_both_directions(tmp_path, monkeypatch):
    _police, _thief, (ours, theirs) = await play(tmp_path, monkeypatch, moves=CHASE)
    for report in (ours, theirs):
        audit = report.summaries[0]["audit"]
        assert audit["passed"] and not audit["skipped"], report.summaries[0]["note"]
        assert report.summaries[0]["opponent_audit_present"] is True


async def test_a_settled_sub_game_writes_its_three_files(tmp_path, monkeypatch):
    police, _thief, (ours, _) = await play(tmp_path, monkeypatch, moves=CHASE)
    written = sorted(path.name for path in police.series_dir.iterdir())
    assert written == [f"config_{ours.game_id}_g01.json", f"log_{ours.game_id}_g01.json",
                       summary_name(1)]
    summary = json.loads((police.series_dir / summary_name(1)).read_text(encoding="utf-8"))
    assert not [key for key in SUMMARY_KEYS if key not in summary]


async def test_the_log_artifact_carries_both_sealed_chains(tmp_path, monkeypatch):
    police, _thief, (ours, _) = await play(tmp_path, monkeypatch, moves=CHASE)
    log = json.loads(
        (police.series_dir / f"log_{ours.game_id}_g01.json").read_text(encoding="utf-8"))
    assert log["records"] and log["opponent_records"], "half a log certifies half a game"
    assert log["summary"]["result"] == Outcome.CAPTURE.value


async def test_a_pinned_self_play_rehearsal_plays_every_sub_game_in_its_own_seat(
        tmp_path, monkeypatch):
    """The launcher's shape: both seats pinned, so neither is ever asked to play the other."""
    police, thief, (ours, theirs) = await play(
        tmp_path, monkeypatch, moves=CHASE, num_games=2, fixed_seat=True)
    assert police.schedule() == thief.schedule() == (1, 2)
    assert len(ours.summaries) == len(theirs.summaries) == 2
    assert ours.settled and theirs.settled
    assert [s["our_role"] for s in ours.summaries] == [Role.POLICE.value] * 2


async def test_a_silent_opponent_is_classified_and_never_crashes(tmp_path, monkeypatch):
    """One seat alone: nobody greets it, so its own budget ends the series by rule."""
    patch_plan(monkeypatch)
    police, _thief = pair(tmp_path)
    police.client.target = None
    report = await police.run()
    assert not report.settled and report.summaries[0]["outcome"] == "technical_loss"
    assert "SPAR-N09" in report.summaries[0]["note"]
