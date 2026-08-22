"""Integrity and physics: what a revealed chain must be true of, and what it must NOT be judged on.

Two of these tests guard against re-introducing a bug the kit already paid for in a real league
game: judging a peer's ``move`` SPELLING instead of its position trail called an honest, sealed
series TAMPERED, and treating a positionless reveal as an offence failed an honest schema.
"""

from __future__ import annotations

import pytest

from pursuit.kit.audit_physics import (
    NO_STEP,
    Scan,
    cell_of,
    recompute,
    scan_records,
    step_of,
)
from pursuit.kit.records import MOVED, PLACED_BARRIER, Sealer
from tests.unit.kit.records_fixtures import (
    BARRIERS_MAX,
    BOARD_SIZE,
    MAX_STEPS,
    counting_nonces,
    sealed_chain,
)

WALK = [(3, 3), (3, 4), (2, 4)]
ARMED = {"board_size": BOARD_SIZE, "barriers_max": BARRIERS_MAX, "max_steps": MAX_STEPS}


def raw_chain(payloads: list[dict]) -> list[dict]:
    """Seal payloads verbatim -- the only way to build a record `turn_payload` would refuse."""
    sealer = Sealer(new_nonce=counting_nonces())
    for payload in payloads:
        sealer.seal(payload)
    return sealer.records


def test_a_clean_chain_scans_with_no_failures() -> None:
    scan = scan_records(sealed_chain(WALK).records, **ARMED)
    assert (scan.failed, scan.tampered) == ([], [])
    assert sorted(scan.revealed_by_step) == [1, 2, 3]
    assert scan.prev_pos == (2, 4)
    assert scan.final_step == 3


def test_a_diagonal_shows_up_as_a_trail_that_advanced_too_far() -> None:
    scan = scan_records(sealed_chain([(3, 3), (4, 4)], moves=["STAY", "MOVE:S"]).records, **ARMED)
    assert scan.failed == [2]
    assert "more than one orthogonal step" in scan.notes[0]


def test_a_position_off_the_board_fails_even_though_the_step_was_adjacent() -> None:
    scan = scan_records(sealed_chain([(0, 5), (0, 6), (0, 7)]).records, **ARMED)
    assert scan.failed == [3]
    assert f"off the {BOARD_SIZE}x{BOARD_SIZE} board" in scan.notes[0]


def test_barrier_placements_are_counted_against_the_signed_quota() -> None:
    chain = sealed_chain(WALK, verdicts=[PLACED_BARRIER] * 3).records
    scan = scan_records(chain, board_size=BOARD_SIZE, barriers_max=2, max_steps=MAX_STEPS)
    assert scan.failed == [3]
    assert "exceeds the signed quota of 2" in scan.notes[0]


def test_the_ceiling_tolerates_one_terminal_step_and_no_more() -> None:
    chain = sealed_chain(WALK).records
    assert scan_records(chain, max_steps=2).failed == []
    assert scan_records(chain, max_steps=1).failed == [3]


def test_a_recognised_token_is_cross_checked_against_the_positions_it_claims() -> None:
    scan = scan_records(sealed_chain([(3, 3), (3, 4)], moves=["STAY", "MOVE:N"]).records, **ARMED)
    assert scan.failed == [2]
    assert "says (-1, 0) but the positions moved (0, 1)" in scan.notes[0]


def test_a_vocabulary_we_do_not_know_is_not_an_offence() -> None:
    """Two real league teams spell their moves `"E"`. The trail is the interop constraint."""
    chain = raw_chain([
        {"step": 1, "position": [3, 3], "move": "STAY", "verdict": MOVED},
        {"step": 2, "position": [3, 4], "move": "E", "verdict": MOVED},
    ])
    assert scan_records(chain, **ARMED).failed == []


def test_a_reveal_with_no_positions_is_a_schema_not_an_offence() -> None:
    chain = raw_chain([{"step": step, "state": "grid=7x7;self=[?, ?]", "move": "E"}
                       for step in (1, 2)])
    scan = scan_records(chain, **ARMED)
    assert (scan.failed, scan.prev_pos) == ([], None)
    assert sorted(scan.revealed_by_step) == [1, 2]


def test_a_mutated_nonce_does_not_reproduce_its_commit() -> None:
    """And the tampered step drops out of the trail, so the next honest one reads as a jump --
    the kit's own cascade, kept because a broken chain is not a chain with one bad link."""
    chain = sealed_chain(WALK).records
    chain[1]["nonce"] = "f" * 32
    scan = scan_records(chain, **ARMED)
    assert scan.tampered == [2] and sorted(scan.failed) == [2, 3]
    assert "we recompute" in scan.notes[0]


def test_a_record_missing_an_envelope_field_fails_rather_than_crashing() -> None:
    chain = sealed_chain(WALK).records
    del chain[0]["nonce"]
    scan = scan_records(chain, **ARMED)
    assert scan.failed == [1]
    assert scan.notes == ["a revealed record is missing payload, nonce or commit"]


def test_junk_the_opponent_controls_fails_a_record_and_never_escapes() -> None:
    chain = raw_chain([{"step": 1, "position": [0, 0], "move": "STAY", "verdict": MOVED}])
    chain[0]["nonce"] = 17
    chain.append("not an object")  # type: ignore[arg-type]
    chain.append({"payload": {"step": "two"}, "nonce": "a" * 32, "commit": "x" * 64})
    scan = scan_records(chain, **ARMED)
    assert sorted(set(scan.failed)) == [NO_STEP, 1]
    assert sorted(set(scan.tampered)) == [NO_STEP, 1]


def test_an_unreadable_position_is_reported_and_the_walk_continues() -> None:
    chain = raw_chain([{"step": 1, "position": "somewhere", "move": "STAY", "verdict": MOVED}])
    scan = scan_records(chain, **ARMED)
    assert scan.failed == [1] and scan.tampered == []
    assert "is not a cell" in scan.notes[0]


@pytest.mark.parametrize(("claim", "expected"), [
    ([2, 4], (2, 4)), (("2", "4"), (2, 4)), ([2], None), ("no", None), (None, None), ({}, None),
])
def test_cell_of_reads_a_cell_or_says_it_is_not_one(claim, expected) -> None:
    assert cell_of(claim) == expected


def test_step_of_and_recompute_absorb_what_they_cannot_read() -> None:
    assert step_of({"step": 4}) == 4
    assert step_of({"step": "four"}) == NO_STEP and step_of(["step"]) == NO_STEP
    assert recompute({"step": 1}, "a" * 32) is not None
    assert recompute({"step": 1}, 17) is None
    assert recompute({"step": {1, 2}}, "a" * 32) is None


def test_an_empty_scan_has_no_final_step() -> None:
    assert Scan().final_step == NO_STEP
