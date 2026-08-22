"""Inbound TurnMessage refusals, driven by the league kit's own fixture.

`vectors/turn_message.json` is COPIED VERBATIM from the reference kit
(`vectors/turn_message.json`, status PROMOTED, SPEC §7.5) and is the authority here: every
one of its seven validation rows is replayed, verdict string included, plus the two
properties `verify_vectors.py` asserts beside the rows -- an unknown key is tolerated, and
removing ANY of the six required keys refuses.

WHY EACH CASE IS REPLAYED TWICE. Our receiver is stricter than the reference on two
points (`step >= 1`, `sender in {police, thief}`); the fixture is the proof that the
strictness never changes a verdict the reference already decided, so `strict=True` and
`strict=False` are asserted to agree on all seven rows. The two strict-only refusals are
then pinned on their own, together with the reference behaviour they diverge from -- if a
future edit quietly makes strict mode the reference again, those two tests fail.
"""

from __future__ import annotations

import json
import pathlib

import pytest

from pursuit.kit.messages import TurnMessage, WireRefusal, validate_turn
from pursuit.kit.messages_validate import ACCEPT, TURN_REQUIRED, turn_verdict

VECTORS = json.loads(
    (pathlib.Path(__file__).parent / "vectors" / "turn_message.json").read_text("utf-8")
)
CASES = VECTORS["validation"]
ACCEPTED = [case["message"] for case in CASES if case["verdict"] == ACCEPT]
REFUSED = [case for case in CASES if case["verdict"] != ACCEPT]
IDS = [case["note"][:40] for case in CASES]


@pytest.mark.parametrize("case", CASES, ids=IDS)
@pytest.mark.parametrize("strict", [False, True])
def test_every_vector_case_gets_its_reference_verdict(case: dict, strict: bool) -> None:
    assert turn_verdict(case["message"], strict=strict) == case["verdict"]


def test_the_fixture_still_carries_all_seven_rows_and_both_properties() -> None:
    assert len(CASES) == 7 and len(ACCEPTED) == 2
    assert any("unknown_field" in message for message in ACCEPTED)


@pytest.mark.parametrize("required", TURN_REQUIRED)
def test_removing_any_required_key_refuses(required: str) -> None:
    stripped = {key: value for key, value in ACCEPTED[0].items() if key != required}
    assert turn_verdict(stripped) != ACCEPT


@pytest.mark.parametrize("message", ACCEPTED, ids=["ten_keys", "unknown_key"])
def test_validate_turn_builds_the_message_on_an_accepted_case(message: dict) -> None:
    built = validate_turn(message)
    assert isinstance(built, TurnMessage)
    assert built.step == message["step"] and built.commit == message["commit"]
    assert built.smell_grid == message["smell_grid"] and built.barrier_placed == [5, 6]
    assert "unknown_field" not in built.to_wire()


@pytest.mark.parametrize("case", REFUSED, ids=[case["note"][:40] for case in REFUSED])
def test_validate_turn_raises_the_vector_verdict_verbatim(case: dict) -> None:
    with pytest.raises(WireRefusal) as caught:
        validate_turn(case["message"])
    assert caught.value.code == "turn_message"
    assert caught.value.message == case["verdict"]


def test_strict_refuses_step_zero_that_the_reference_admits() -> None:
    message = {**ACCEPTED[0], "step": 0}
    assert turn_verdict(message, strict=False) == ACCEPT
    assert turn_verdict(message) == "step: required >= 1"


def test_strict_refuses_an_off_spec_sender_that_the_reference_admits() -> None:
    message = {**ACCEPTED[0], "sender": "cop"}
    assert turn_verdict(message, strict=False) == ACCEPT
    assert turn_verdict(message) == "sender: required 'police' or 'thief'"


def test_a_thief_sender_is_accepted() -> None:
    assert validate_turn({**ACCEPTED[0], "sender": "thief"}).sender == "thief"


@pytest.mark.parametrize(
    ("over", "expected"),
    [
        ({"step": True}, "step: required non-negative int"),
        ({"step": "7"}, "step: required non-negative int"),
        ({"hint": None}, "hint: required str (may be empty)"),
        ({"smell_grid": {"3,3": True}}, "smell_grid: required dict of 'r,c' -> number"),
        ({"smell_grid": {3: 0.9}}, "smell_grid: required dict of 'r,c' -> number"),
        ({"smell_grid": []}, "smell_grid: required dict of 'r,c' -> number"),
        ({"commit": "abc"}, "commit: required 64-char lowercase hex"),
        ({"barrier_placed": [1, 2, 3]}, "barrier_placed: optional [row, col] of ints, or null"),
        ({"capture_claim": [1, True]}, "capture_claim: optional [row, col] of ints, or null"),
    ],
)
def test_the_remaining_field_rules_refuse_as_the_reference_does(over: dict, expected: str) -> None:
    assert turn_verdict({**ACCEPTED[0], **over}) == expected


@pytest.mark.parametrize("tolerated", [{"hint": ""}, {"smell_grid": {}}, {"capture_claim": [1, 2]}])
def test_the_documented_tolerances_are_still_tolerated(tolerated: dict) -> None:
    assert turn_verdict({**ACCEPTED[0], **tolerated}) == ACCEPT


def test_an_integer_intensity_is_a_number() -> None:
    assert turn_verdict({**ACCEPTED[0], "smell_grid": {"3,3": 1}}) == ACCEPT


def test_every_problem_is_named_not_only_the_first() -> None:
    with pytest.raises(WireRefusal) as caught:
        validate_turn({**ACCEPTED[0], "timestamp": "", "commit": "AB", "step": -1})
    assert caught.value.message == (
        "step: required non-negative int; timestamp: required non-empty str; "
        "commit: required 64-char lowercase hex"
    )


def test_a_non_object_payload_refuses_instead_of_crashing() -> None:
    with pytest.raises(WireRefusal, match="turn_message: required object"):
        validate_turn("not an object")  # type: ignore[arg-type]
