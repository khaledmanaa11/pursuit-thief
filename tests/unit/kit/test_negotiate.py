"""`verify_peer` -- one test per refusal code, the accept path, and silence.

The two properties worth more than the sum of the cases below:

* the ORDER. `test_terms_diff_beats_a_broken_signature` pins the one that costs an
  afternoon: a `setting` typo must report `SPAR-N03` (a constitution disagreement), never
  `SPAR-N04`, which sends the other team auditing its hashing instead.
* OMISSION NEVER REFUSES. Every optional negotiate extra is deleted in turn and the
  greeting must still be accepted. A guard that fail-fasts on a silent peer refuses the
  unmodified reference peer, which declares none of them, and App. E rule 35 zeroes BOTH
  teams for the technical loss.

No network, no clock, no opponent process: every case is a wire dict.
"""

from __future__ import annotations

import pytest

from pursuit.kit.canonical import game_uid, terms_signature
from pursuit.kit.negotiate import Agreed, Refused, verify_peer
from tests.unit.kit.negotiate_fixtures import (
    CFG,
    DELETE,
    OPPONENT,
    THEIR_NONCE,
    greeting,
    identity,
    peer_greeting,
    peer_wire,
)

OPTIONAL_EXTRAS = ("role", "sub_game_number", "identity", "info_mode", "game_uid",
                   "scent_model_sha256", "wire_shape_sha256", "info_mode_sha256",
                   "smell_binding_sha256")


def accept(**overrides) -> Agreed:
    """Verify the peer's greeting against ours, with *overrides* on the peer's wire."""
    return verify_peer(our_group_id=CFG.group_id, ours=greeting(), raw=peer_wire(**overrides))


def refuse(**overrides) -> str:
    """The stable code the peer's overridden greeting is refused with."""
    with pytest.raises(Refused) as caught:
        accept(**overrides)
    return caught.value.code


def test_a_complementary_greeting_is_agreed():
    agreed = accept()
    assert agreed.game_id == f"{CFG.group_id}-vs-{OPPONENT}"
    assert agreed.game_uid == game_uid(CFG.terms.terms_dict(), CFG.group_id, OPPONENT)
    assert (agreed.opponent_group, agreed.opponent_role) == (OPPONENT, "thief")
    assert agreed.terms == CFG.terms.terms_dict()


def test_the_signature_we_verify_is_terms_signature_over_the_signers_own_nonce():
    """Each peer signs with ITS nonce; we re-sign the terms we received with theirs."""
    wire = peer_wire()
    assert wire["signature"] == terms_signature(wire["terms"], THEIR_NONCE)
    assert accept().game_uid


def test_game_id_and_uid_are_derived_from_the_sorted_pair_not_from_the_declaration():
    """Both sides derive the same ids, so neither side's declaration is authority."""
    theirs = verify_peer(our_group_id=OPPONENT, ours=peer_greeting(),
                         raw=greeting().to_wire())
    assert (theirs.game_id, theirs.game_uid) == (accept().game_id, accept().game_uid)


@pytest.mark.parametrize("key", OPTIONAL_EXTRAS)
def test_omitting_any_optional_extra_never_refuses(key):
    assert accept(**{key: DELETE}).opponent_group == OPPONENT


@pytest.mark.parametrize(("key", "value"), [("role", 7), ("sub_game_number", "1"),
                                            ("game_uid", 5), ("scent_model_sha256", 42)])
def test_an_uncomparable_declaration_is_silence_not_a_mismatch(key, value):
    assert accept(**{key: value}).opponent_group == OPPONENT


def test_a_group_id_only_in_the_identity_block_still_names_the_opponent():
    assert accept(group_id=DELETE).opponent_group == OPPONENT


def test_n00_a_greeting_that_is_not_an_object():
    with pytest.raises(Refused, match="SPAR-N00") as caught:
        verify_peer(our_group_id=CFG.group_id, ours=greeting(), raw=["terms"])
    assert caught.value.code == "SPAR-N00"


def test_n01_no_terms_at_all_is_a_wire_shape_fault_on_their_side():
    assert refuse(terms=DELETE) == "SPAR-N01"


def test_n02_terms_that_are_not_an_object():
    assert refuse(terms="board_size=7") == "SPAR-N02"


def test_n02_terms_missing_one_of_the_signed_fourteen():
    incomplete = dict(CFG.terms.terms_dict())
    incomplete.pop("num_games")
    with pytest.raises(Refused, match="num_games"):
        accept(terms=incomplete)


def test_n03_terms_that_do_not_value_equal_ours():
    # NOT "Haifa": that is the arena we ourselves signed from 2026-08-23 (agreed with
    # `salareen`), so it no longer differs and this case would assert nothing.
    assert refuse(terms={**CFG.terms.terms_dict(), "setting": "Tel Aviv"}) == "SPAR-N03"


def test_terms_diff_beats_a_broken_signature():
    """A constitution disagreement must never be reported as a hashing bug."""
    assert refuse(terms={**CFG.terms.terms_dict(), "max_steps": 40},
                  signature="0" * 64) == "SPAR-N03"


@pytest.mark.parametrize("wire", [{"nonce": DELETE}, {"signature": DELETE},
                                  {"nonce": ""}, {"nonce": 123}])
def test_n04_no_usable_nonce_signature_pair(wire):
    assert refuse(**wire) == "SPAR-N04"


def test_n04_a_signature_that_does_not_verify():
    assert refuse(signature="a" * 64) == "SPAR-N04"


def test_n05_a_declared_lock_hash_that_differs():
    assert refuse(scent_model_sha256="f" * 64) == "SPAR-N05"


def test_n06_a_greeting_for_a_different_sub_game():
    assert refuse(sub_game_number=3) == "SPAR-N06"


def test_n07_both_peers_declared_the_same_seat():
    assert refuse(role="police") == "SPAR-N07"


def test_n08_a_greeting_that_names_no_group_id_anywhere():
    assert refuse(group_id=DELETE, identity={}) == "SPAR-N08"


def test_n10_a_declared_uid_that_is_not_the_one_we_derive():
    assert refuse(game_uid="1e73c318-5b29-4a7b-1c60-ecb8286265f0") == "SPAR-N10"


def test_a_uid_declared_from_the_flat_terms_is_agreed():
    declared = game_uid(CFG.terms.terms_dict(), OPPONENT, CFG.group_id)
    assert accept(game_uid=declared).game_uid == declared


def test_verifying_under_an_id_we_did_not_sign_with_is_our_bug_not_their_refusal():
    """The wrong-input uid of kit WARNINGS section 2: right locally, wrong cross-team."""
    with pytest.raises(ValueError, match="not the id we signed with"):
        verify_peer(our_group_id="someone-else", ours=greeting(), raw=peer_wire())


@pytest.mark.parametrize(("bad", "expected"), [("", ValueError), (None, TypeError)])
def test_our_group_id_must_be_a_non_empty_string(bad, expected):
    with pytest.raises(expected, match="our_group_id"):
        verify_peer(our_group_id=bad, ours=greeting(), raw=peer_wire())


def test_a_bystanders_greeting_carries_our_terms_and_fails_only_on_pairing():
    """Identical signed terms are not proof of a counterpart -- only pairing is."""
    bystander = peer_wire(peer_greeting(group_id="zz-bystander", role="police"))
    with pytest.raises(Refused) as caught:
        verify_peer(our_group_id=CFG.group_id, ours=greeting(), raw=bystander)
    assert caught.value.code == "SPAR-N07"
    assert bystander["terms"] == CFG.terms.terms_dict()
    assert bystander["identity"] == identity("zz-bystander")
