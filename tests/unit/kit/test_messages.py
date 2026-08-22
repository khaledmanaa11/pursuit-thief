"""The four `reference-v3` wire shapes: field set, null policy, round trips, shape gates.

THE NULL POLICY IS THE POINT OF HALF THIS FILE. TurnMessage emits explicit `null`s and
Negotiation omits them, and the two rules are asserted against each other here because a
single `asdict` shared by both would look correct in review and silently declare a `null`
lock the far side may compare against. The kit's own `sparring/proto/messages.py` splits
them the same way.

`from_wire` is tested for BOTH directions of its tolerance: an unknown key passes (the
extension seam) and a missing required key raises rather than defaulting -- a defaulted
`commit` is a move nobody sealed.

`validate_negotiation` and `validate_audit` are SHAPE gates. Nothing here asserts a
signature, a pairing rule or a re-hash: those are NEG's and SEAL's, and duplicating them
would refuse a greeting twice in two vocabularies.
"""

from __future__ import annotations

import pytest

from pursuit.kit.messages import (
    AuditPayload,
    ControlMessage,
    Negotiation,
    TurnMessage,
    WireRefusal,
    validate_audit,
    validate_negotiation,
)

TURN_KEYS = {
    "step", "sender", "commit", "hint", "smell_grid", "timestamp",
    "barrier_placed", "capture_claim", "claim_response", "win_claim",
}
COMMIT = "a" * 64
GREETING = {"terms": {"board_size": 7}, "nonce": "ab12", "signature": "cd34", "group_id": "khm"}
AUDIT = {"sender": "thief", "records": [{"step": 1}], "result_claim": "survival"}


def turn(**over: object) -> TurnMessage:
    """A minimally-built TurnMessage; keyword arguments override any field."""
    fields = {"step": 3, "sender": "police", "commit": COMMIT, "hint": "north"}
    return TurnMessage(**{**fields, **over})


def test_turn_message_emits_every_key_with_explicit_nulls() -> None:
    wire = turn().to_wire()
    assert set(wire) == TURN_KEYS
    assert wire["capture_claim"] is None and wire["win_claim"] is None
    assert wire["smell_grid"] == {} and wire["timestamp"] == ""


def test_turn_message_round_trips_through_the_wire() -> None:
    original = turn(smell_grid={"3,3": 0.9}, timestamp="t", barrier_placed=[5, 6])
    assert TurnMessage.from_wire(original.to_wire()) == original


def test_from_wire_ignores_an_unknown_key() -> None:
    built = TurnMessage.from_wire({**turn().to_wire(), "unknown_field": {"anything": 1}})
    assert built == turn()


@pytest.mark.parametrize("missing", ["step", "sender", "commit", "hint"])
def test_from_wire_refuses_to_default_a_missing_required_field(missing: str) -> None:
    wire = {key: value for key, value in turn().to_wire().items() if key != missing}
    with pytest.raises(TypeError, match=missing):
        TurnMessage.from_wire(wire)


def test_control_message_carries_its_defaults_and_round_trips() -> None:
    control = ControlMessage(kind="status", sender="police")
    wire = control.to_wire()
    assert wire["sub_game_number"] == 1 and wire["status"] == "" and wire["payload"] is None
    assert ControlMessage.from_wire({**wire, "extra": 1}) == control


def test_negotiation_omits_none_but_keeps_empty_containers() -> None:
    wire = Negotiation(**GREETING).to_wire()
    assert set(wire) == {"terms", "nonce", "signature", "group_id", "identity"}
    assert wire["identity"] == {}


def test_negotiation_keeps_a_declared_lock_and_round_trips() -> None:
    greeting = Negotiation(**GREETING, game_uid="u", scent_model_sha256="ff")
    wire = greeting.to_wire()
    assert wire["game_uid"] == "u" and wire["scent_model_sha256"] == "ff"
    assert Negotiation.from_wire({**wire, "unknown": 1}) == greeting


def test_validate_negotiation_accepts_a_bare_four_key_greeting() -> None:
    assert validate_negotiation(dict(GREETING)) == Negotiation(**GREETING)


def test_validate_negotiation_accepts_the_optional_extras() -> None:
    raw = {**GREETING, "role": "police", "sub_game_number": 3, "identity": {"group_id": "khm"}}
    assert validate_negotiation(raw).sub_game_number == 3


@pytest.mark.parametrize(
    ("over", "expected"),
    [
        ({"terms": "flat"}, "terms: required object"),
        ({"nonce": ""}, "nonce: required non-empty str"),
        ({"group_id": None}, "group_id: required non-empty str"),
        ({"identity": []}, "identity: optional object"),
        ({"sub_game_number": True}, "sub_game_number: optional int, or null"),
        ({"role": 7}, "role: optional str, or null"),
        ({"game_uid": 7}, "game_uid: optional str, or null"),
    ],
)
def test_validate_negotiation_refuses_a_broken_shape(over: dict, expected: str) -> None:
    with pytest.raises(WireRefusal) as caught:
        validate_negotiation({**GREETING, **over})
    assert caught.value.code == "negotiation" and caught.value.message == expected


def test_validate_audit_accepts_a_sealed_chain_and_round_trips() -> None:
    payload = validate_audit(dict(AUDIT))
    assert payload == AuditPayload(**AUDIT) and payload.to_wire() == AUDIT


@pytest.mark.parametrize(
    ("over", "expected"),
    [
        ({"sender": ""}, "sender: required non-empty str"),
        ({"records": {"step": 1}}, "records: required list of objects"),
        ({"records": [{"step": 1}, "tampered"]}, "records: required list of objects"),
        ({"result_claim": None}, "result_claim: required non-empty str"),
    ],
)
def test_validate_audit_refuses_a_broken_shape(over: dict, expected: str) -> None:
    with pytest.raises(WireRefusal) as caught:
        validate_audit({**AUDIT, **over})
    assert caught.value.code == "audit_payload" and caught.value.message == expected


def test_validate_audit_names_every_problem_at_once() -> None:
    with pytest.raises(WireRefusal) as caught:
        validate_audit({"sender": "", "records": 1, "result_claim": ""})
    assert caught.value.message.count("; ") == 2


@pytest.mark.parametrize("validator", [validate_audit, validate_negotiation])
def test_a_non_object_payload_refuses_instead_of_crashing(validator: object) -> None:
    with pytest.raises(WireRefusal, match="required object"):
        validator(["not", "an", "object"])  # type: ignore[operator]
