"""The mutual audit end to end: the four layers, the verdict, and what the report may say.

The divergent-form case is the one that matters most for interop. Its payload, nonce and both
hashes are transcribed from ``vectors/commit_reveal.json`` via fact sheet A §3.2: a peer that
built its commit from the book's ch.5 listing instead of the release's reference construction is
NOT tampering, but it is unverifiable, and the report has to say the second without asserting
the first.
"""

from __future__ import annotations

from pursuit.kit.audit import audit_records, check_binding, skipped
from pursuit.kit.audit_physics import scan_records
from tests.unit.kit.records_fixtures import (
    BARRIERS_MAX,
    BOARD_SIZE,
    MAX_STEPS,
    played_from,
    sealed_chain,
)

WALK = [(3, 3), (3, 4), (2, 4)]
ARMED = {"board_size": BOARD_SIZE, "barriers_max": BARRIERS_MAX, "max_steps": MAX_STEPS}

#: vectors/commit_reveal.json, case #1 and its divergent-forms block.
DIVERGENT_PAYLOAD = {"step": 1, "state": "grid=7x7;self=[4, 3];barriers=[]", "position": [4, 3],
                     "move": "MOVE:S", "intent": "truth", "hint": "I keep to the main avenues."}
DIVERGENT_NONCE = "112233445566778899aabbccddeeff00"
REFERENCE_FORM = "aa6420e2d3a907d6c140856caecbb351b4d5ad98e381549c28268669af378dcc"
BOOK_CH5_FORM = "833e47c675448a9072660b984d8514a5786792372f415caea1b0d4348b301875"

ADVICE = "THREE different commit constructions"


def revealed(commit: str) -> list[dict]:
    return [{"payload": DIVERGENT_PAYLOAD, "nonce": DIVERGENT_NONCE, "commit": commit}]


def test_a_clean_sealed_chain_passes_every_armed_layer() -> None:
    sealer = sealed_chain(WALK)
    result = audit_records(sealer.records, played=played_from(sealer), **ARMED)
    assert result.passed and not result.skipped
    assert (result.failed_steps, result.tampered_steps, result.detail) == ([], [], "")
    assert result.verified_steps == 3


def test_the_reference_construction_verifies_and_the_book_listing_does_not() -> None:
    assert audit_records(revealed(REFERENCE_FORM)).passed
    result = audit_records(revealed(BOOK_CH5_FORM))
    assert not result.passed and result.tampered_steps == [1]
    assert ADVICE in result.detail


def test_a_mutated_nonce_is_reported_as_tampering_with_both_canonical_forms() -> None:
    chain = sealed_chain(WALK).records
    chain[2]["nonce"] = "f" * 32
    result = audit_records(chain, **ARMED)
    assert not result.passed and result.tampered_steps == [3] and result.failed_steps == [3]
    assert "our canonical form of their payload" in result.detail
    assert result.verified_steps == 2


def test_a_physics_failure_never_carries_the_serialization_advice() -> None:
    """Printed under a physics complaint it sends an honest team hunting a bug it does not have."""
    result = audit_records(sealed_chain([(3, 3), (4, 4)], moves=["STAY", "MOVE:S"]).records,
                           **ARMED)
    assert not result.passed and result.tampered_steps == []
    assert ADVICE not in result.detail


def test_an_unarmed_audit_is_hollow_and_the_armed_one_catches_the_same_log() -> None:
    """The kit's first revision passed a wholly fabricated game -- a walk at coordinates no
    7x7 board has -- because the only check was re-hashing each record against the commit
    embedded in that same record. Trail continuity needs no arming; the BOUNDS do."""
    fabricated = sealed_chain([(9, 9), (9, 10)]).records
    assert audit_records(fabricated).passed
    armed = audit_records(fabricated, **ARMED)
    assert not armed.passed and armed.failed_steps == [1, 2]


def test_binding_catches_a_turn_that_was_played_but_withheld_from_the_reveal() -> None:
    sealer = sealed_chain(WALK)
    played = played_from(sealer)
    result = audit_records(sealer.records[:2], played=played, **ARMED)
    assert result.failed_steps == [3]
    assert "withheld turn" in result.detail


def test_binding_catches_a_reveal_that_is_a_different_game_than_the_wire() -> None:
    sealer = sealed_chain(WALK)
    played = {**played_from(sealer), 2: "0" * 64}
    result = audit_records(sealer.records, played=played, **ARMED)
    assert result.failed_steps == [2]
    assert "different game than the one on the wire" in result.detail


def test_binding_catches_a_step_revealed_inside_our_range_but_never_received() -> None:
    sealer = sealed_chain(WALK)
    played = {step: commit for step, commit in played_from(sealer).items() if step != 2}
    result = audit_records(sealer.records, played=played, **ARMED)
    assert result.failed_steps == [2]
    assert "never received in play" in result.detail


def test_binding_tolerates_the_steps_past_the_frontier_we_consumed() -> None:
    """A game legitimately ends before the receiver drains the sender's final messages."""
    sealer = sealed_chain(WALK)
    played = {step: commit for step, commit in played_from(sealer).items() if step < 3}
    assert audit_records(sealer.records, played=played, **ARMED).passed


def test_binding_reads_the_step_keys_a_json_round_trip_turned_into_strings() -> None:
    sealer = sealed_chain(WALK)
    played = {str(step): commit for step, commit in played_from(sealer).items()}
    assert audit_records(sealer.records, played=played, **ARMED).passed
    scan = scan_records(sealer.records, **ARMED)
    check_binding(scan, played)
    assert scan.failed == []


def test_to_wire_carries_the_four_public_fields_and_keeps_the_accusation_local() -> None:
    chain = sealed_chain(WALK).records
    chain[0]["nonce"] = "f" * 32
    wire = audit_records(chain, **ARMED).to_wire()
    assert set(wire) == {"passed", "verified_steps", "failed_steps", "skipped"}
    assert wire["passed"] is False and wire["skipped"] is False


def test_a_game_that_never_settled_records_a_skipped_audit_not_a_passed_one() -> None:
    result = skipped()
    assert result.skipped and not result.passed and result.verified_steps == 0
    assert "never reached settlement" in result.detail
    assert result.to_wire() == {"passed": False, "verified_steps": 0, "failed_steps": [],
                                "skipped": True}
