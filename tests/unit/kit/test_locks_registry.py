"""The eight registered lock docs, byte-for-byte, against the kit's pinned hashes.

This is the load-bearing half: the doc never crosses the wire, only its hash does, and
both-declare-and-differ REFUSES. So it is not enough that our doc *describes* the same
model -- it has to serialize the same field set, or two correct implementations refuse each
other for no reason at all. Each registration is therefore asserted twice: the doc equals
the kit's registered object, and its hash equals the ``sha256`` the kit pinned.

Fixtures: ``tests/unit/kit/vectors/locked_model.json`` and ``smell_binding.json``, copied
verbatim from the interop kit (kit ``vectors/INDEX.md``).
"""

from __future__ import annotations

import pytest

from pursuit.kit.locks import (
    LOCK_DOC_KEYS,
    LOCK_FAMILIES,
    doc_for,
    hash_for,
    lock_doc,
    lock_hash,
    our_locks,
    registered_names,
)
from tests.unit.kit.locks_vectors import load_vector

LOCKED_MODEL = load_vector("locked_model.json")
SMELL_BINDING = load_vector("smell_binding.json")
REGISTERED = LOCKED_MODEL["registered"]


def _entry(name: str) -> dict:
    return next(e for e in REGISTERED if e["doc"]["name"] == name)


@pytest.mark.parametrize("entry", REGISTERED, ids=lambda e: e["doc"]["name"])
def test_every_registration_is_reproduced_byte_for_byte(entry):
    doc = entry["doc"]
    ours = doc_for(doc["family"], doc["name"])
    assert ours == doc
    assert hash_for(doc["family"], doc["name"]) == entry["sha256"]


def test_the_registry_covers_the_four_families_and_nothing_else():
    assert LOCK_FAMILIES == ("scent_model", "wire_shape", "info_mode", "smell_binding")
    covered = {(e["doc"]["family"], e["doc"]["name"]) for e in REGISTERED}
    ours = {(family, name) for family in LOCK_FAMILIES for name in registered_names(family)}
    assert ours == covered


def test_registered_names_raises_on_an_unknown_family():
    with pytest.raises(KeyError, match="hardware_spec"):
        registered_names("hardware_spec")


def test_declared_key_is_the_family_stem_plus_sha256():
    """The wire key the kit publishes for each family; a stem drift is a silent no-declare."""
    for entry in REGISTERED:
        assert entry["declared_as"] == f"{entry['doc']['family']}_sha256"
    assert SMELL_BINDING["declaration"]["declared_key"] == "smell_binding_sha256"
    assert set(SMELL_BINDING["declaration"]["registered"]) == set(registered_names("smell_binding"))


def test_the_declaration_example_hashes_equal_our_registry():
    """The kit's own worked example of what rides the negotiate extras."""
    example = LOCKED_MODEL["declaration_example"]
    assert example["scent_model_sha256"] == hash_for("scent_model", "multiplicative_book_v1")
    assert example["wire_shape_sha256"] == hash_for("wire_shape", "reference-v3")
    assert example["info_mode_sha256"] == hash_for("info_mode", "belief")


def test_the_binding_doc_carries_the_pinned_grid_digests():
    """The commit_grid_v1 example is computed, not transcribed, so it must land on the kit's
    two pinned digests -- including the empty grid, which is an INPUT, not a gap."""
    example = doc_for("smell_binding", "commit_grid_v1")["example"]
    pinned = {tuple(sorted(v["grid"].items())): v["sha256"]
              for v in SMELL_BINDING["digest"]["vectors"]}
    assert example["smell_grid_sha256"] == pinned[tuple(sorted(example["smell_grid"].items()))]
    assert example["empty_grid_sha256"] == pinned[()]


def test_our_locks_declares_the_four_wire_keys():
    declared = our_locks("subtractive_chebyshev_v1", "reference-v3", "belief", "none")
    assert set(declared) == {f"{family}_sha256" for family in LOCK_FAMILIES}
    assert declared["scent_model_sha256"] == _entry("subtractive_chebyshev_v1")["sha256"]
    assert declared["wire_shape_sha256"] == _entry("reference-v3")["sha256"]
    assert declared["info_mode_sha256"] == _entry("belief")["sha256"]
    assert declared["smell_binding_sha256"] == _entry("none")["sha256"]


def test_our_locks_can_declare_the_book_scent_model():
    """``scent_model`` is selectable, so the declaration must follow the running model."""
    declared = our_locks("multiplicative_book_v1", "reference-v3", "belief", "none")
    assert declared["scent_model_sha256"] == _entry("multiplicative_book_v1")["sha256"]


def test_our_locks_refuses_an_unregistered_model_name():
    """The error case: a silent fallback would declare a model we are not running, and
    both-declare-and-differ refuses."""
    with pytest.raises(KeyError, match="info_mode"):
        our_locks("subtractive_chebyshev_v1", "reference-v3", "omniscient", "none")


def test_doc_for_raises_on_an_unregistered_pair():
    with pytest.raises(KeyError, match="bookletter-v4"):
        doc_for("wire_shape", "bookletter-v4")


def test_lock_doc_builds_the_closed_key_set():
    doc = lock_doc("info_mode", "belief", {"a": 1}, {"b": 2})
    assert tuple(sorted(doc)) == tuple(sorted(LOCK_DOC_KEYS))
    assert doc["family"] == "info_mode" and doc["params"] == {"a": 1}


def test_lock_doc_refuses_an_unknown_family():
    with pytest.raises(ValueError, match="hardware_spec"):
        lock_doc("hardware_spec", "whatever", {}, {})


def test_lock_hash_is_lowercase_hex_over_the_canonical_doc():
    digest = lock_hash(lock_doc("info_mode", "belief", {}, {}))
    assert len(digest) == 64 and all(c in "0123456789abcdef" for c in digest)


def test_lock_hash_refuses_a_doc_with_the_wrong_key_set():
    """An unvalidated doc hashes to a value no opponent can reproduce, which reads on the
    wire as a lock mismatch rather than as our own bug."""
    with pytest.raises(ValueError, match="lock doc must have exactly"):
        lock_hash({"family": "info_mode", "name": "belief", "params": {}})
