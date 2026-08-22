"""Unit behaviour of `pursuit.kit.canonical` -- happy path and error path per function.

The kit's own vectors are replayed in `test_canonical_vectors.py`; this file
pins the properties the fixtures cannot state as bytes: that construction order
never reaches the hash, that the nonce rides OUTSIDE the sealed object behind a
single `|`, that the uid is the raw digest with no RFC-4122 stamping, and that
every argument a peer controls is type-checked instead of being silently
rendered into an f-string.
"""

from __future__ import annotations

import hashlib
import uuid

import pytest

from pursuit.kit import canonical

TERMS = {"board_size": 7, "num_games": 6, "setting": "Haifa", "decay_per_step": 0.1}
NONCE = "112233445566778899aabbccddeeff00"
PAYLOAD = {"step": 1, "move": "MOVE:S", "hint": "אני ליד הכיכר 🙂"}
UNSERIALIZABLE = {"barriers": {(1, 1)}}


def test_canonical_str_sorts_keys_and_drops_whitespace() -> None:
    assert canonical.canonical_str({"b": 1, "a": {"d": 4, "c": 3}}) == '{"a":{"c":3,"d":4},"b":1}'


def test_canonical_str_ignores_construction_order() -> None:
    assert canonical.canonical_str({"a": 1, "b": 2}) == canonical.canonical_str({"b": 2, "a": 1})


def test_canonical_str_rejects_an_unserializable_object() -> None:
    with pytest.raises(TypeError):
        canonical.canonical_str(UNSERIALIZABLE)


def test_canonical_bytes_are_utf8_not_escapes() -> None:
    raw = canonical.canonical_bytes({"hint": "א"})
    assert raw.decode("utf-8") == '{"hint":"א"}'
    assert b"\\u" not in raw


def test_canonical_bytes_rejects_an_unserializable_object() -> None:
    with pytest.raises(TypeError):
        canonical.canonical_bytes(UNSERIALIZABLE)


def test_canonical_hash_is_sha256_of_the_canonical_bytes() -> None:
    expected = hashlib.sha256(canonical.canonical_bytes(PAYLOAD)).hexdigest()
    assert canonical.canonical_hash(PAYLOAD) == expected


def test_canonical_hash_rejects_an_unserializable_object() -> None:
    with pytest.raises(TypeError):
        canonical.canonical_hash(UNSERIALIZABLE)


def test_commit_binds_the_whole_payload_and_the_nonce() -> None:
    sealed = canonical.commit(PAYLOAD, NONCE)
    assert sealed != canonical.commit(PAYLOAD, canonical.new_nonce())
    assert sealed != canonical.commit({**PAYLOAD, "move": "MOVE:N"}, NONCE)


def test_commit_keeps_the_nonce_outside_the_sealed_object() -> None:
    """The book ch.5 listing seals it inside; that is a different, wrong hash."""
    assert canonical.commit(PAYLOAD, NONCE) != canonical.canonical_hash({**PAYLOAD, "nonce": NONCE})


def test_commit_separator_is_one_pipe() -> None:
    """A bare join or `||` verifies against itself forever and fails every peer."""
    sealed = canonical.commit(PAYLOAD, NONCE)
    body = canonical.canonical_str(PAYLOAD)
    for wrong in (f"{body}{NONCE}", f"{body}||{NONCE}", f"{NONCE}|{body}"):
        assert hashlib.sha256(wrong.encode("utf-8")).hexdigest() != sealed


def test_commit_rejects_a_non_str_nonce() -> None:
    """An int nonce would render as `123` in the f-string and hash silently."""
    with pytest.raises(TypeError, match="nonce"):
        canonical.commit(PAYLOAD, 112233)


def test_commit_rejects_an_unserializable_payload() -> None:
    with pytest.raises(TypeError):
        canonical.commit(UNSERIALIZABLE, NONCE)


def test_terms_signature_is_the_commit_construction() -> None:
    assert canonical.terms_signature(TERMS, NONCE) == canonical.commit(TERMS, NONCE)


def test_terms_signature_changes_with_the_signers_nonce() -> None:
    assert canonical.terms_signature(TERMS, NONCE) != canonical.terms_signature(TERMS, "0" * 32)


def test_terms_signature_rejects_a_non_str_nonce() -> None:
    with pytest.raises(TypeError, match="nonce"):
        canonical.terms_signature(TERMS, None)


def test_game_uid_is_order_independent() -> None:
    assert canonical.game_uid(TERMS, "b-team", "a-team") == canonical.game_uid(TERMS, "a-team",
                                                                              "b-team")


def test_game_uid_is_the_raw_digest_with_no_rfc_bits_stamped() -> None:
    """A uuid4-from-bytes helper would rewrite 6 bits and produce a wrong id."""
    seed = f'{canonical.canonical_str(TERMS)}|a-team|b-team'
    digest = hashlib.sha256(seed.encode("utf-8")).digest()[:16]
    assert uuid.UUID(canonical.game_uid(TERMS, "a-team", "b-team")).bytes == digest


def test_game_uid_changes_when_the_terms_widen() -> None:
    assert canonical.game_uid(TERMS, "a-team", "b-team") != canonical.game_uid(
        {**TERMS, "network": {"my_port": 8801}}, "a-team", "b-team")


def test_game_uid_rejects_a_non_str_group() -> None:
    with pytest.raises(TypeError, match="group_b"):
        canonical.game_uid(TERMS, "a-team", 7)


def test_game_uid_rejects_unserializable_terms() -> None:
    with pytest.raises(TypeError):
        canonical.game_uid(UNSERIALIZABLE, "a-team", "b-team")


def test_game_id_sorts_the_pair_instead_of_naming_us_first() -> None:
    assert canonical.game_id("khm-mn17", "aleph") == "aleph-vs-khm-mn17"
    assert canonical.game_id("aleph", "khm-mn17") == "aleph-vs-khm-mn17"


def test_game_id_rejects_a_non_str_group() -> None:
    with pytest.raises(TypeError, match="group_a"):
        canonical.game_id(None, "b-team")


def test_new_nonce_is_32_lowercase_hex_characters() -> None:
    nonce = canonical.new_nonce()
    assert len(nonce) == 32
    assert nonce == nonce.lower()
    int(nonce, 16)


def test_new_nonce_is_unpredictable_not_a_counter() -> None:
    assert len({canonical.new_nonce() for _ in range(100)}) == 100


def test_new_nonce_takes_no_seed() -> None:
    """No caller may pin it: a guessable nonce voids the hiding property."""
    with pytest.raises(TypeError):
        canonical.new_nonce(1234)
