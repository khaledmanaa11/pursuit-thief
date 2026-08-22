"""Every row of the kit's four handshake decision tables, plus each function's error case.

Fixtures are the interop kit's own JSON, copied verbatim into ``tests/unit/kit/vectors/``
(``locked_model.json``, ``pairing_declaration.json``, ``uid_declaration.json``,
``delivery_contract.json``; kit ``vectors/INDEX.md``). They are asserted ROW BY ROW rather
than summarised, because a decision table promotes on its refusals, not on its happy path.

The doc/registry half of the lock layer is asserted in ``test_locks_registry.py``.
"""

from __future__ import annotations

import pytest

from pursuit.kit.locks import (
    delivery_decision,
    lock_decision,
    pairing_decision,
    uid_declaration_decision,
)
from tests.unit.kit.locks_vectors import load_vector

LOCKED_MODEL = load_vector("locked_model.json")
PAIRING = load_vector("pairing_declaration.json")
UID = load_vector("uid_declaration.json")
DELIVERY = load_vector("delivery_contract.json")


@pytest.mark.parametrize("row", LOCKED_MODEL["refusal_rule"], ids=lambda r: r["note"][:40])
def test_lock_decision_matches_every_refusal_row(row):
    assert lock_decision(row["ours"], row["theirs"]) == row["decision"]


def test_lock_decision_omission_is_never_refusal():
    """The property that keeps the unmodified reference peer -- which declares nothing --
    playable. Asserted over every registered hash, in both directions."""
    hashes = [entry["sha256"] for entry in LOCKED_MODEL["registered"]]
    assert hashes
    assert all(lock_decision(h, None) == "play" for h in hashes)
    assert all(lock_decision(None, h) == "play" for h in hashes)


def test_lock_decision_treats_an_uncomparable_value_as_silence():
    """The error case: a peer's non-string declaration must not reach
    ``secrets.compare_digest`` (TypeError through the handshake = rule 36 against us), and
    must not be read as a mismatch either -- a type choice never costs a game."""
    real = LOCKED_MODEL["registered"][0]["sha256"]
    assert lock_decision(real, 12345) == "play"
    assert lock_decision(["not", "a", "hash"], real) == "play"


@pytest.mark.parametrize("row", PAIRING["refusal_rule"], ids=lambda r: r["note"][:40])
def test_pairing_decision_matches_every_refusal_row(row):
    assert pairing_decision(row["ours"], row["theirs"]) == row["decision"]


def test_pairing_omission_never_refuses_and_both_fields_can_refuse():
    rows = PAIRING["refusal_rule"]
    assert all(pairing_decision(r["ours"], {}) == "play" for r in rows)
    assert all(pairing_decision({}, r["theirs"]) == "play" for r in rows)
    # Or one of the two declared fields is decoration.
    assert {"refuse:sub_game", "refuse:role"} <= {r["decision"] for r in rows}


def test_pairing_decision_rejects_a_non_dict_argument():
    with pytest.raises(TypeError, match="theirs"):
        pairing_decision({"role": "thief"}, "police")
    with pytest.raises(TypeError, match="mine"):
        pairing_decision(None, {"role": "thief"})


def test_pairing_decision_ignores_a_boolean_sub_game_number():
    """``bool`` is an ``int`` subclass, so an unguarded isinstance check would compare
    ``True`` against sub-game 1 and refuse a game over a peer's encoder bug."""
    assert pairing_decision({"sub_game_number": 1}, {"sub_game_number": True}) == "play"


@pytest.mark.parametrize("row", UID["refusal_rule"], ids=lambda r: r["note"][:40])
def test_uid_declaration_matches_every_refusal_row(row):
    assert uid_declaration_decision(row["ours"], row["theirs"]) == row["decision"]


def test_uid_declaration_omission_never_refuses():
    rows = UID["refusal_rule"]
    assert all(uid_declaration_decision(r["ours"], None) == "play" for r in rows)
    assert all(uid_declaration_decision(None, r["theirs"]) == "play" for r in rows)


def test_uid_declaration_refuses_the_wider_config_derivation():
    """The one row that makes the declaration worth sending: two VALID uuids from one
    derivation over two inputs, differing only against the opponent."""
    example = UID["worked_example"]
    assert example["identical"] is False
    assert uid_declaration_decision(
        example["from_flat_terms"], example["from_a_wider_config"]) == "refuse"


@pytest.mark.parametrize("row", DELIVERY["arrivals"], ids=lambda r: r["note"][:40])
def test_delivery_decision_matches_every_arrival_row(row):
    assert delivery_decision(DELIVERY["state"], row["arrival"]) == row["decision"]


def test_delivery_redelivery_absorbs_but_equivocation_stays_loud():
    """Dedupe keys on the COMMIT, not on ``(kind, step)``: a ``(kind, step)`` key collapses
    a retry and a second, different commit into one silent answer, losing the evidence."""
    assert {"absorb", "equivocation"} <= {r["decision"] for r in DELIVERY["arrivals"]}


def test_delivery_no_reorder_window_turns_a_retry_race_into_a_violation():
    case = DELIVERY["no_reorder_window"]
    assert delivery_decision(case["state"], case["arrival"]) == case["decision"] == "violation"


def test_delivery_uncomparable_commit_for_a_played_step_is_equivocation():
    """Transport tolerance, no rules tolerance: a played step whose redelivery cannot be
    PROVEN identical is not absorbed."""
    state = {"played": {"1": "c1"}, "window": 2, "next": 2}
    assert delivery_decision(state, {"step": 1, "commit": None}) == "equivocation"


def test_delivery_decision_raises_on_a_missing_state_key():
    """The error case: defaulting ``next`` or ``window`` invents an ordering nobody sealed."""
    with pytest.raises(KeyError, match="next"):
        delivery_decision({"played": {}, "window": 2}, {"step": 1, "commit": "c1"})
    with pytest.raises(KeyError, match="commit"):
        delivery_decision(DELIVERY["state"], {"step": 3})
