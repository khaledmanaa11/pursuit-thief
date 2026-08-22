"""The refusal vocabulary itself, and the only way a refusal can travel.

Every tool of this wire answers `{"ok": True}`, so a refusal cannot be a return value. The
kit's own peer therefore never tells the other side why it left; `refusal_control` is the
push-back that turns a silent departure into a diagnosis the opponent can act on -- and the
`status` / `quit` split is what lets them tell "you are not my counterpart" (we are still
waiting, inside the same budget) from "we are done".
"""

from __future__ import annotations

import pytest

from pursuit.kit import negotiate_refusals as refusals
from pursuit.kit.negotiate import KIND_QUIT, KIND_STATUS, Refused, refusal_control

ABORTING = tuple(code for code in refusals.CODES if code not in refusals.TOLERATED)


def test_the_eleven_codes_are_unique_and_in_decision_order():
    assert len(set(refusals.CODES)) == len(refusals.CODES)
    numbered = tuple(f"SPAR-N{index:02d}" for index in range(len(refusals.CODES)))
    assert numbered == refusals.CODES


def test_only_the_two_pairing_codes_are_tolerated():
    """A bystander fails only pairing; terms drift and a bad signature never wait."""
    assert refusals.TOLERATED == (refusals.SUB_GAME_MISMATCH, refusals.ROLE_COLLISION)


def test_a_refusal_carries_its_code_in_the_message_an_operator_greps():
    exc = refusals.no_group_id()
    assert isinstance(exc, Refused)
    assert exc.code == "SPAR-N08"
    assert str(exc).startswith("SPAR-N08: ") and exc.message in str(exc)


def test_the_terms_diff_names_every_key_that_differs_and_prints_both_canonical_forms():
    exc = refusals.terms_differ({"board_size": 7, "setting": "New York"},
                                {"board_size": 7, "setting": "Haifa"})
    assert "setting: ours='New York' theirs='Haifa'" in exc.message
    assert '{"board_size":7,"setting":"Haifa"}' in exc.message
    assert "board_size: ours" not in exc.message


def test_the_diff_degrades_rather_than_exploding_on_an_unserialisable_greeting():
    """A builder that raises turns a codified refusal into a crash -- their rule-36 win."""
    exc = refusals.terms_differ({"cop_start": (0, 0)}, {"cop_start": {0, 1}})
    assert "{0, 1}" in exc.message and exc.code == "SPAR-N03"


def test_the_budget_refusal_names_the_last_refusal_it_waited_through():
    assert "last refusal SPAR-N06" in refusals.budget_exhausted("SPAR-N06").message
    assert "last refusal" not in refusals.budget_exhausted().message


@pytest.mark.parametrize("code", refusals.TOLERATED)
def test_a_tolerated_refusal_travels_as_status_because_we_are_still_waiting(code):
    control = refusal_control(Refused(code, "a bystander"), sender="police", sub_game_number=2)
    assert (control.kind, control.status) == (KIND_STATUS, code)
    assert control.sub_game_number == 2


@pytest.mark.parametrize("code", ABORTING)
def test_an_aborting_refusal_travels_as_quit(code):
    control = refusal_control(Refused(code, "we are done"), sender="thief", sub_game_number=1)
    assert (control.kind, control.sender) == (KIND_QUIT, "thief")


def test_the_control_payload_carries_the_whole_diagnosis_on_the_wire():
    exc = refusals.signature_mismatch()
    wire = refusal_control(exc, sender="police", sub_game_number=1).to_wire()
    assert wire["payload"] == {"code": exc.code, "message": exc.message}
    assert set(wire) == {"kind", "sender", "sub_game_number", "status", "step_budget",
                         "payload"}


@pytest.mark.parametrize(("kwargs", "expected"), [
    ({"sender": "cop"}, ValueError),
    ({"sub_game_number": 0}, ValueError),
    ({"sub_game_number": "1"}, TypeError),
])
def test_refusal_control_refuses_an_argument_we_built_wrong(kwargs, expected):
    fields = {"sender": "police", "sub_game_number": 1}
    with pytest.raises(expected):
        refusal_control(refusals.no_group_id(), **{**fields, **kwargs})


def test_refusal_control_refuses_anything_that_is_not_a_refusal():
    with pytest.raises(TypeError, match="Refused"):
        refusal_control(ValueError("SPAR-N08"), sender="police", sub_game_number=1)
