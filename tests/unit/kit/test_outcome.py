"""The kit's outcome/scoring/role rules, and the one claim that matters most.

THE CENTRAL ASSERTION HERE IS AN EQUALITY, NOT A LITERAL. ``pursuit.kit.outcome`` refuses to
carry the kit's ``SCORES`` and ``TIE_SCORE`` numbers in ``src/`` (CLAUDE.md rule 1), so the
table is built from the shipped ``config/police/game_params.json``. That indirection is only
safe if the two agree, and a league that scores one series two ways is exactly the rule-35
contradiction the book zeroes. So ``KIT_SCORES``/``KIT_TIE_SCORE`` below are transcribed
verbatim from the kit's ``sparring/rules/outcome.py`` and asserted against what the loader
produces: a drift in EITHER direction is a red test here, before it is an argument on league day.

Literals are legitimate in a test file for the same reason they are forbidden in the source --
this file's whole job is to pin the numbers the source must not invent.
"""

from __future__ import annotations

import pathlib

import pytest

from pursuit.kit.outcome import (
    ZEROED,
    Outcome,
    Role,
    is_tie_row,
    natural_role,
    role_for,
    score_for,
    scores_from,
    settled_outcome,
    tie_score,
)
from pursuit.shared.config import load_game_params

SHIPPED = pathlib.Path(__file__).resolve().parents[3] / "config" / "police" / "game_params.json"

#: Transcribed from the kit's sparring/rules/outcome.py -- SCORES, read as (police, thief).
KIT_SCORES = {
    Outcome.CAPTURE: (20, 5),
    Outcome.SURVIVAL: (5, 10),
    Outcome.TIMEOUT: (0, 0),
    Outcome.TECHNICAL_LOSS: (0, 0),
    Outcome.TAMPER_FORFEIT: (0, 0),
}
#: The kit's module-level TIE_SCORE.
KIT_TIE_SCORE = 2


class _PartialParams:
    """GameParams-shaped, with ``score_technical_loss_thief`` missing on purpose."""

    score_capture_cop = 20
    score_capture_thief = 5
    score_survival_cop = 5
    score_survival_thief = 10
    score_technical_loss_cop = 0
    score_tie = "2"


@pytest.fixture
def params():
    return load_game_params(SHIPPED)


def test_the_shipped_scoring_reproduces_the_kits_table(params) -> None:
    assert scores_from(params) == KIT_SCORES


def test_the_shipped_tie_award_matches_the_kits(params) -> None:
    assert tie_score(params) == KIT_TIE_SCORE


def test_scores_from_names_the_score_field_it_cannot_read() -> None:
    with pytest.raises(TypeError, match="score_technical_loss_thief"):
        scores_from(_PartialParams())


def test_tie_score_refuses_a_non_integer_award() -> None:
    with pytest.raises(TypeError, match="score_tie"):
        tie_score(_PartialParams())


def test_score_for_reads_the_column_belonging_to_the_role(params) -> None:
    scores = scores_from(params)
    assert score_for(scores, Outcome.CAPTURE, Role.POLICE) == KIT_SCORES[Outcome.CAPTURE][0]
    assert score_for(scores, Outcome.CAPTURE, Role.THIEF) == KIT_SCORES[Outcome.CAPTURE][1]
    # The wire spellings coerce, so a role read off a message needs no conversion at the call.
    assert score_for(scores, "survival", "thief") == KIT_SCORES[Outcome.SURVIVAL][1]


def test_score_for_refuses_an_outcome_the_table_has_no_row_for(params) -> None:
    scores = scores_from(params)
    del scores[Outcome.TIMEOUT]
    with pytest.raises(KeyError, match="timeout"):
        score_for(scores, Outcome.TIMEOUT, Role.POLICE)


def test_score_for_refuses_a_role_that_is_not_a_seat(params) -> None:
    with pytest.raises(ValueError, match="referee"):
        score_for(scores_from(params), Outcome.CAPTURE, "referee")


def test_the_other_seat_of_the_other_seat_is_this_one() -> None:
    assert Role.POLICE.other is Role.THIEF
    assert Role.THIEF.other.other is Role.THIEF


def test_a_zero_zero_sanction_is_never_reported_as_a_tie() -> None:
    for outcome in ZEROED:
        assert is_tie_row(outcome, 0, 0) is False


def test_equal_scores_on_a_played_outcome_are_a_tie_row() -> None:
    assert is_tie_row(Outcome.CAPTURE, 7, 7) is True
    assert is_tie_row(Outcome.CAPTURE, 20, 5) is False


def test_is_tie_row_refuses_an_outcome_that_is_not_one() -> None:
    with pytest.raises(ValueError, match="tie"):
        is_tie_row("tie", 2, 2)


def test_clean_audits_leave_the_played_outcome_standing() -> None:
    assert settled_outcome(Outcome.CAPTURE, True, True) == (Outcome.CAPTURE, True)


def test_a_failed_audit_is_itself_the_settlement() -> None:
    assert settled_outcome(Outcome.CAPTURE, True, False) == (Outcome.TAMPER_FORFEIT, True)


def test_a_zeroed_outcome_settles_without_any_audit() -> None:
    assert settled_outcome(Outcome.TIMEOUT, False, False) == (Outcome.TIMEOUT, True)


def test_a_played_outcome_nobody_verified_does_not_settle() -> None:
    assert settled_outcome(Outcome.SURVIVAL, False, False) == (Outcome.SURVIVAL, False)


def test_settled_outcome_refuses_an_outcome_that_is_not_one() -> None:
    with pytest.raises(ValueError, match="draw"):
        settled_outcome("draw", True, True)


def test_odd_sub_games_play_the_natural_role_and_even_ones_the_other() -> None:
    got = [role_for(Role.POLICE, n).value for n in range(1, 7)]
    assert got == ["police", "thief"] * 3


def test_role_for_refuses_a_sub_game_number_below_the_first() -> None:
    with pytest.raises(ValueError, match="start at the first"):
        role_for(Role.POLICE, 0)
    with pytest.raises(TypeError, match="int"):
        role_for(Role.POLICE, "1")


def test_the_alphabetically_first_group_is_police_in_the_odd_sub_games() -> None:
    assert natural_role("khm-mn17", "team-zeta") is Role.POLICE
    assert natural_role("team-zeta", "khm-mn17") is Role.THIEF


def test_natural_role_refuses_a_pair_with_no_order_to_break() -> None:
    with pytest.raises(ValueError, match="no alphabetical order"):
        natural_role("khm-mn17", "khm-mn17")
    with pytest.raises(ValueError, match="their_group"):
        natural_role("khm-mn17", "")
    with pytest.raises(TypeError, match="our_group"):
        natural_role(None, "khm-mn17")
