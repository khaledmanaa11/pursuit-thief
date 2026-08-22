"""Making one sentence legal on the kit's hint channel -- literal text only.

No runtime, no provider, no `await`: the two rules the kit's channel adds are
string rules, so they are asserted against string inputs.
"""

from __future__ import annotations

import pytest

from pursuit.kit import hint_bridge_text as module
from pursuit.kit.hint_bridge_text import legalise, strip_digits
from pursuit.shared.deception_types import ClaimKind, DeceptionPlan, Intent
from pursuit.shared.hint_guard import assert_no_coordinates
from pursuit.shared.inference import Region
from tests.unit.kit.bridge_fakes import fake_language

CAP = 5
PLAN = DeceptionPlan(
    intent=Intent.TRUTH, kind=ClaimKind.LOCATION,
    claimed_region=Region.NORTH, true_region=Region.NORTH,
)


@pytest.fixture
def context():
    return fake_language().bluff_context


def test_strip_digits_drops_every_digit_bearing_token() -> None:
    assert strip_digits("I am near row 3 column 4 tonight") == "I am near row column tonight"


def test_strip_digits_drops_a_token_that_only_partly_carries_a_digit() -> None:
    """On a 7x7 board a lone "3" names a row, and so does "3rd"."""
    assert strip_digits("heading 3rd street") == "heading street"


def test_strip_digits_leaves_digit_free_text_alone_but_normalises_whitespace() -> None:
    assert strip_digits("quiet  by   the docks") == "quiet by the docks"


def test_strip_digits_of_an_all_digit_sentence_is_empty() -> None:
    """Never raises: `legalise` is what decides what to do about that."""
    assert strip_digits("3 4 5") == ""


def test_legalise_leaves_a_short_clean_hint_unchanged(context) -> None:
    assert legalise("Quiet by the docks", PLAN, context, hint_max_words=CAP) == (
        "Quiet by the docks"
    )


def test_legalise_cuts_to_the_signed_cap(context) -> None:
    """The cap is the kit's negotiated `terms.hint_max_words`, which is not
    necessarily the `hint_word_limit` `compose_outgoing` already enforced."""
    text = "one two three four five six seven eight"
    assert len(legalise(text, PLAN, context, hint_max_words=CAP).split()) == CAP


def test_legalise_strips_digits_before_it_counts(context) -> None:
    """Dropping a token can only lower the count, so stripping never pushes a
    legal hint back over the cap."""
    out = legalise("I sit 3 blocks north of you", PLAN, context, hint_max_words=CAP)
    assert not any(char.isdigit() for char in out)
    assert out == "I sit blocks north."  # `truncate` drops a dangling preposition


def test_tokenwise_stripping_already_dismantles_every_coordinate_shape(context) -> None:
    """Both of `hint_guard`'s patterns need digits, and every digit-bearing
    token is gone by then -- so on today's code the shared guard cannot fire.
    Asserted, not assumed: this is what makes the next case a REGRESSION test
    rather than a test of an unreachable branch."""
    out = legalise("keep to row 3 column 4", PLAN, context, hint_max_words=15)
    assert out == "keep to row column"
    assert_no_coordinates(out)


def test_the_shared_guard_still_refuses_a_shape_the_stripper_let_through(
    context, monkeypatch
) -> None:
    """Rule 27's belt. `strip_digits` is neutered here on purpose: if it ever
    stopped catching a shape, `assert_no_coordinates` must still send the hint
    to the coordinate-free bank rather than let it reach the wire."""
    monkeypatch.setattr(module, "strip_digits", lambda text: text)
    assert legalise("keep to 3,4", PLAN, context, hint_max_words=15) == context.hint_bank.line


def test_text_that_reduces_to_nothing_falls_back_to_the_bank(context) -> None:
    assert legalise("3 4 5", PLAN, context, hint_max_words=CAP) == context.hint_bank.line


def test_the_bank_is_asked_for_the_same_claim_that_was_planned(context) -> None:
    """Falling back changes the wording and never the intent (rule 25)."""
    legalise("", PLAN, context, hint_max_words=CAP)
    assert context.hint_bank.selected == (PLAN, context.arena)


def test_a_banked_line_is_capped_and_stripped_too(context) -> None:
    context.hint_bank.line = "the 3rd precinct is one two three four five six"
    out = legalise("", PLAN, context, hint_max_words=CAP)
    assert not any(char.isdigit() for char in out)
    assert len(out.split()) <= CAP


@pytest.mark.parametrize("cap", [0, -1, "15", 15.0, True, None])
def test_legalise_refuses_a_cap_that_is_not_a_positive_int(context, cap: object) -> None:
    """The cap is a signed term; there is no sane default to substitute."""
    with pytest.raises(ValueError, match="hint_max_words"):
        legalise("Quiet by the docks", PLAN, context, hint_max_words=cap)
