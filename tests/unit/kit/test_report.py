"""Loading a series, and turning it into rows and one aggregate.

THE REFUSAL COMES FIRST because it is the expensive one to get wrong. A report
missing a sub-game is internally perfect -- its totals sum, its wins count, its
tie identity holds -- so no check either team runs alone can see it. Only the
cross-team join can, and by then it is the rule-35 contradiction that scores 0
for BOTH teams. `load_series` refuses before anything is assembled.

The aggregate tests pin the three readings that a league argument turns on: a
SERIES tie is not a row tie, the tie award is ADDED to each side (`series_add`),
and a zeroed sub-game is a sanction credited to nobody rather than a level game.
"""

from __future__ import annotations

import json

import pytest

from pursuit.kit.report import (
    IncompleteSeries,
    UnsettledSubGameError,
    assemble_result,
    load_series,
    series_commit,
    summary_name,
)
from pursuit.kit.report_summary import read_summary
from tests.unit.kit.report_fixtures import (
    NO_AUDIT,
    NUM_GAMES,
    OURS,
    PAIR,
    SCORES,
    THEIRS,
    TIE_SCORE,
    alternating,
    series,
    summary,
    write_series,
)


def _rows(outcomes):
    return assemble_result(series(outcomes), groups=PAIR, scores=SCORES, tie_score=TIE_SCORE)


def test_a_series_missing_a_sub_game_is_refused_by_number(tmp_path):
    write_series(tmp_path, series(alternating())[:-1])
    with pytest.raises(IncompleteSeries) as exc:
        load_series(tmp_path, NUM_GAMES)
    assert f"missing [{NUM_GAMES}]" in str(exc.value)
    assert "rule 35" in str(exc.value)


def test_a_complete_series_loads_in_order(tmp_path):
    write_series(tmp_path, series(alternating()))
    loaded = load_series(tmp_path, NUM_GAMES)
    assert [item["sub_game_number"] for item in loaded] == list(range(1, NUM_GAMES + 1))


def test_num_games_must_be_a_positive_int(tmp_path):
    with pytest.raises(ValueError, match="positive int"):
        load_series(tmp_path, 0)


def test_a_summary_missing_a_required_key_is_named(tmp_path):
    write_series(tmp_path, [summary(1)])
    path = tmp_path / summary_name(1)
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc.pop("tokens")
    path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(KeyError, match="tokens"):
        read_summary(path, 1)


def test_a_summary_that_numbers_itself_wrongly_is_refused(tmp_path):
    write_series(tmp_path, [summary(1)])
    with pytest.raises(ValueError, match="numbers itself"):
        read_summary(tmp_path / summary_name(1), 2)


def test_summary_name_refuses_a_non_number():
    with pytest.raises(TypeError, match="must be int"):
        summary_name("1")


def test_the_commit_is_reused_from_the_summaries():
    assert series_commit(series(alternating())).startswith("a1ef")


def test_summaries_that_disagree_about_the_commit_are_refused():
    summaries = series(alternating())
    summaries[2]["github_commit"] = "b" * 40
    with pytest.raises(ValueError, match="disagree about the commit"):
        series_commit(summaries)


def test_a_series_with_no_commit_at_all_is_refused():
    summaries = [summary(1, github_commit=None)]
    with pytest.raises(ValueError, match="rule 53"):
        series_commit(summaries)


def test_totals_wins_and_ties_are_derived_from_the_rows():
    rows, final = _rows(alternating())
    assert final["total_score"] == {OURS: 90, THEIRS: 30}
    assert final["sub_games_won"] == {OURS: NUM_GAMES, THEIRS: 0}
    assert final["ties"] == 0
    assert final["winner_group"] == OURS
    assert final["series_tie"] is False
    assert final["tokens_total_series"] == {OURS: 15 * NUM_GAMES, THEIRS: 0}
    assert [row["result"] for row in rows] == alternating()


def test_a_level_series_adds_the_tie_award_to_both_sides():
    """Every sub-game had a winner; the SERIES is what tied."""
    _, final = _rows(["capture"] * NUM_GAMES)
    assert final["series_tie"] is True
    assert final["winner_group"] is None
    assert final["ties"] == 0, "a series tie is not a row tie"
    assert final["total_score"] == dict.fromkeys(PAIR, 75 + TIE_SCORE)
    assert final["tie_score_each"] == TIE_SCORE


def test_a_zeroed_sub_game_is_never_a_tie_row():
    rows, final = _rows(["timeout"] * NUM_GAMES)
    assert [row["tie"] for row in rows] == [False] * NUM_GAMES
    assert [row["winner_group"] for row in rows] == [None] * NUM_GAMES
    assert final["ties"] == 0
    assert final["total_score"] == dict.fromkeys(PAIR, TIE_SCORE)


def test_a_played_sub_game_with_no_audit_exchange_never_settles():
    summaries = series(alternating())
    summaries[0]["opponent_audit_present"] = False
    with pytest.raises(UnsettledSubGameError, match="NOT settled"):
        assemble_result(summaries, groups=PAIR, scores=SCORES, tie_score=TIE_SCORE)


def test_a_zeroed_sub_game_settles_without_an_audit():
    """A sanction needs no corroboration: nobody scored anything to dispute."""
    summaries = series(["timeout"] * NUM_GAMES)
    for item in summaries:
        item["audit"] = dict(NO_AUDIT)
        item["opponent_audit_present"] = False
    _, final = assemble_result(summaries, groups=PAIR, scores=SCORES, tie_score=TIE_SCORE)
    assert final["sub_games_won"] == dict.fromkeys(PAIR, 0)


def test_a_failed_audit_turns_the_row_into_a_tamper_forfeit():
    summaries = series(alternating())
    summaries[0]["audit"] = {**summaries[0]["audit"], "passed": False, "failed_steps": [3]}
    rows, _ = assemble_result(summaries, groups=PAIR, scores=SCORES, tie_score=TIE_SCORE)
    assert rows[0]["result"] == "tamper_forfeit"
    assert rows[0]["audit"] == {"log_verified": False, "tampered": True}
    assert rows[0]["score"] == dict.fromkeys(PAIR, 0)


def test_summaries_naming_another_opponent_are_refused():
    summaries = series(alternating())
    summaries[1]["opponent_group"] = "someone-else"
    with pytest.raises(ValueError, match="the series names"):
        assemble_result(summaries, groups=PAIR, scores=SCORES, tie_score=TIE_SCORE)


def test_a_gap_in_the_sub_game_numbers_is_refused():
    summaries = series(alternating())
    summaries[-1]["sub_game_number"] = NUM_GAMES + 1
    with pytest.raises(ValueError, match="not 1.."):
        assemble_result(summaries, groups=PAIR, scores=SCORES, tie_score=TIE_SCORE)


def test_a_series_is_between_exactly_two_groups():
    with pytest.raises(ValueError, match="exactly two groups"):
        assemble_result(series(["capture"]), groups=(OURS,), scores=SCORES,
                        tie_score=TIE_SCORE)
