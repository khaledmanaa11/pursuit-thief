"""The result's own arithmetic: rows, totals, the tie allowance, league fields.

Split from `test_bundle_check.py` at the 150-line gate; the helpers are shared
through `bundle_fixtures.py`.

WHAT THESE PIN IS THAT NOTHING IS TAKEN ON TRUST. Totals are the sum of the
rows, wins and ties are counted off them, and `tokens_total_series` is the
per-row sum -- so a declared aggregate that disagrees with the rows it claims
to summarise is refused even though the file is internally tidy. The one
allowance above the sum is the series tie award, and it is conditioned on a
COHERENT tie: equal totals, no winner, and the flag actually set.
"""

from __future__ import annotations

from pursuit.kit.bundle_check import validate_bundle
from tests.unit.kit.bundle_fixtures import (
    GROUPS,
    copy_bundle,
    edit_result,
    level_series,
    zero_first_row,
)

FIRST, SECOND = GROUPS
#: App. F's series tie score, transcribed from the kit's own `TIE_SCORE`. A
#: literal belongs in a test: pinning the number is what this file is for.
TIE_AWARD = 2


def _bundle(tmp_path, mutate):
    bundle = copy_bundle(tmp_path / "set")
    edit_result(bundle, mutate)
    return bundle


def test_a_declared_total_that_is_not_the_sum_is_refused(tmp_path):
    def inflate(doc):
        doc["final_result"]["total_score"][FIRST] += 5

    failures = validate_bundle(_bundle(tmp_path, inflate))
    assert len(failures) == 1
    assert "must be the sum of the sub-game scores" in failures[0]


def test_a_zeroed_row_may_not_call_itself_a_tie(tmp_path):
    """A 0-0 sub-game is a sanction credited to nobody, never a level game."""
    failures = validate_bundle(_bundle(tmp_path, zero_first_row))
    assert len(failures) == 1
    assert "tie flag" in failures[0]


def test_an_honestly_tied_series_may_declare_the_award(tmp_path):
    bundle = _bundle(tmp_path, lambda doc: level_series(doc, TIE_AWARD))
    assert validate_bundle(bundle, tie_score=TIE_AWARD) == []
    assert validate_bundle(bundle) == [], "an equal positive delta is accepted unaided"


def test_the_award_must_be_the_one_the_pair_agreed(tmp_path):
    bundle = _bundle(tmp_path, lambda doc: level_series(doc, TIE_AWARD + 3))
    failures = validate_bundle(bundle, tie_score=TIE_AWARD)
    assert len(failures) == 1
    assert "COHERENT series tie" in failures[0]


def test_the_award_without_a_tie_stays_refused(tmp_path):
    """The flag alone must not buy points: the totals have to be level too."""

    def fake_tie(doc):
        doc["final_result"]["series_tie"] = True
        doc["final_result"]["total_score"] = {FIRST: 92, SECOND: 32}

    failures = validate_bundle(_bundle(tmp_path, fake_tie))
    assert any("COHERENT series tie" in line for line in failures)


def test_winner_group_may_not_name_the_loser(tmp_path):
    def flip(doc):
        doc["final_result"]["winner_group"] = SECOND
        doc["final_result"]["diversity_reward_applied"] = {FIRST: False, SECOND: False}

    failures = validate_bundle(_bundle(tmp_path, flip))
    assert any("winner_group=" in line for line in failures)


def test_equal_totals_mean_no_winner_and_a_declared_tie(tmp_path):
    def level_but_claimed(doc):
        level_series(doc, TIE_AWARD)
        doc["final_result"]["series_tie"] = False
        doc["final_result"]["winner_group"] = FIRST

    failures = validate_bundle(_bundle(tmp_path, level_but_claimed))
    assert any("there is NO winner" in line for line in failures)


def test_sub_games_won_must_derive_from_the_rows(tmp_path):
    def overclaim(doc):
        doc["final_result"]["sub_games_won"] = {FIRST: 6, SECOND: 1}

    failures = validate_bundle(_bundle(tmp_path, overclaim))
    assert len(failures) == 1
    assert "sub_games_won must derive" in failures[0]


def test_the_row_identity_carries_the_zeroed_rows(tmp_path):
    """won + ties + zeroed == num_sub_games; the naive identity misses a sanction."""

    def miscount(doc):
        doc["final_result"]["ties"] = 2

    failures = validate_bundle(_bundle(tmp_path, miscount))
    assert len(failures) == 1
    assert "won + tie rows + zeroed rows" in failures[0]


def test_tokens_total_series_is_the_sum_of_the_rows(tmp_path):
    def inflate(doc):
        doc["final_result"]["tokens_total_series"] = {FIRST: 900, SECOND: 0}

    failures = validate_bundle(_bundle(tmp_path, inflate))
    assert len(failures) == 1
    assert "sum of the per-row tokens" in failures[0]


def test_a_scalar_token_value_is_a_shape_verdict_not_a_traceback(tmp_path):
    def malformed(doc):
        doc["sub_games"][0]["tokens"] = 12

    failures = validate_bundle(_bundle(tmp_path, malformed))
    assert any("numeric maps" in line for line in failures)


def test_a_negative_game_count_is_arithmetic_nonsense(tmp_path):
    def negative(doc):
        doc["final_result"]["games_played_including_this"] = {FIRST: 1, SECOND: -7}

    failures = validate_bundle(_bundle(tmp_path, negative))
    assert len(failures) == 1
    assert "non-negative" in failures[0]


def test_an_unclaimed_null_game_count_is_legal(tmp_path):
    def unclaimed(doc):
        doc["final_result"]["games_played_including_this"] = {FIRST: 1, SECOND: None}

    assert validate_bundle(_bundle(tmp_path, unclaimed)) == []


def test_the_diversity_reward_may_not_go_to_the_loser(tmp_path):
    def wrong_side(doc):
        doc["final_result"]["diversity_reward_applied"] = {FIRST: False, SECOND: True}

    failures = validate_bundle(_bundle(tmp_path, wrong_side))
    assert len(failures) == 1
    assert "only to the WINNER" in failures[0]


def test_the_disarmed_friendly_posture_stays_legal(tmp_path):
    """Unbumped counts and an all-false reward beside a real winner: correct."""

    def friendly(doc):
        doc["final_result"]["games_played_including_this"] = dict.fromkeys(GROUPS, 0)
        doc["final_result"]["diversity_reward_applied"] = dict.fromkeys(GROUPS, False)

    assert validate_bundle(_bundle(tmp_path, friendly)) == []


def test_sub_games_as_a_map_is_a_verdict_not_a_crash(tmp_path):
    def remap(doc):
        doc["sub_games"] = {str(row["sub_game_number"]): row for row in doc["sub_games"]}

    assert any("list of row objects" in line
               for line in validate_bundle(_bundle(tmp_path, remap)))


def test_a_result_short_of_the_declared_series_is_the_dropped_game_shape(tmp_path):
    def drop(doc):
        doc["sub_games"] = doc["sub_games"][:-1]
        doc["num_sub_games"] = len(doc["sub_games"])

    failures = validate_bundle(_bundle(tmp_path, drop))
    assert any("the declaration promised 6 sub-games" in line for line in failures)
