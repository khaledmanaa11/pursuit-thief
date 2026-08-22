"""Every CORE vector of the interop kit, replayed against `pursuit.kit.canonical`.

The five JSON files under `tests/unit/kit/vectors/` are copied VERBATIM from the
third-party Cop-Thief League interop kit, https://github.com/Imreec/copthief-league-protocol
(`vectors/{canonical_json,commit_reveal,terms_signature,game_uid,uid_declaration}.json`).
They are fixtures, not our numbers: nothing here may be edited to make a test
pass. No kit code was executed to produce them or these results.

Passing every case is what makes our hashes byte-compatible with any other
conformant team -- our agreement signature verifies, both sides derive the same
`game_uid`, and the opponent's audit re-hash of our revealed log reproduces our
commits instead of raising a false tamper_forfeit that zeroes both teams.

The last two tests are the CONTROL: a planted `ensure_ascii=True` serializer,
the single likeliest clean-room divergence. It reproduces every ASCII vector
exactly -- which is why a suite of ASCII-only fixtures would ship the bug -- and
misses every Hebrew/emoji one.
"""

from __future__ import annotations

import hashlib
import json
import pathlib

import pytest

from pursuit.kit import canonical

VECTORS = pathlib.Path(__file__).parent / "vectors"


def _vec(name: str) -> dict:
    return json.loads((VECTORS / f"{name}.json").read_text(encoding="utf-8"))


CANON = _vec("canonical_json")
SEAL = _vec("commit_reveal")
TERMS = _vec("terms_signature")
UID = _vec("game_uid")
DECL = _vec("uid_declaration")


def _cases(fixture: dict) -> list:
    """Parametrize over a fixture's vectors, using each case's note as the id."""
    return [pytest.param(c, id=(c.get("note") or "case")[:60]) for c in fixture["vectors"]]


def _planted_escaping_str(obj: object) -> str:
    """The wrong canonicalizer: json.dumps' ensure_ascii=True DEFAULT."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def _non_ascii(fixture: dict) -> list:
    dumped = [(c, json.dumps(c, ensure_ascii=False)) for c in fixture["vectors"]]
    return [c for c, text in dumped if any(ord(ch) > 127 for ch in text)]


@pytest.mark.parametrize("case", _cases(CANON))
def test_canonical_str_reproduces_the_vector_bytes(case: dict) -> None:
    assert canonical.canonical_str(case["object"]) == case["canonical"]
    assert canonical.canonical_bytes(case["object"]) == case["canonical"].encode("utf-8")


@pytest.mark.parametrize("case", _cases(CANON))
def test_canonical_hash_reproduces_the_vector_digest(case: dict) -> None:
    assert canonical.canonical_hash(case["object"]) == case["sha256"]


def test_our_flags_are_the_flags_the_fixture_declares() -> None:
    """The fixture states sort_keys/ensure_ascii/separators; bind ours to them."""
    flags = CANON["serialization"]
    assert (flags["sort_keys"], flags["ensure_ascii"]) == (True, False)
    for case in CANON["vectors"]:
        assert canonical.canonical_str(case["object"]) == json.dumps(
            case["object"], sort_keys=flags["sort_keys"], ensure_ascii=flags["ensure_ascii"],
            separators=tuple(flags["separators"]))


@pytest.mark.parametrize("case", _cases(SEAL))
def test_commit_reproduces_the_vector(case: dict) -> None:
    assert canonical.commit(case["payload"], case["nonce"]) == case["commit"]


def test_commit_is_the_reference_form_not_the_two_book_forms() -> None:
    """The three published constructions, all distinct; ours is reference_form."""
    dv = SEAL["divergent_forms"]
    ours = canonical.commit(dv["payload"], dv["nonce"])
    ch5 = canonical.canonical_hash({**dv["payload"], "nonce": dv["nonce"]})
    snippet = hashlib.sha256(f"{dv['nonce']}|{dv['payload']['move']}".encode()).hexdigest()
    assert ours == dv["reference_form"]
    assert ch5 == dv["book_ch5_listing_form"] and ours != ch5
    assert snippet == dv["book_audit_snippet_form"] and ours != snippet
    assert len({ours, ch5, snippet}) == 3


@pytest.mark.parametrize("case", _cases(TERMS))
def test_terms_signature_reproduces_the_vector(case: dict) -> None:
    assert canonical.terms_signature(case["terms"], case["nonce"]) == case["signature"]
    assert len(case["terms"]) == 14


@pytest.mark.parametrize("case", _cases(UID))
def test_game_uid_and_game_id_reproduce_the_vectors(case: dict) -> None:
    assert canonical.game_uid(case["terms"], case["group_a"], case["group_b"]) == case["game_uid"]
    assert canonical.game_id(case["group_a"], case["group_b"]) == case["game_id"]


def test_swapping_the_group_order_changes_neither_id() -> None:
    uids = {canonical.game_uid(c["terms"], c["group_a"], c["group_b"]) for c in UID["vectors"]}
    ids = {canonical.game_id(c["group_a"], c["group_b"]) for c in UID["vectors"]}
    assert len(uids) == 1 and len(ids) == 1


def test_game_id_names_the_four_artifact_files() -> None:
    gid = canonical.game_id("team-aleph", "team-bet")
    names = UID["artifact_filenames"]
    assert names["declaration"] == f"declaration_{gid}.json"
    assert names["result"] == f"result_{gid}.json"
    assert names["config"] == f"config_{gid}_g<NN>.json"
    assert names["log"] == f"log_{gid}_g<NN>.json"


def test_uid_from_flat_terms_differs_from_uid_from_a_wider_config() -> None:
    """The failure that actually happened cross-team: right derivation, wrong input."""
    we = DECL["worked_example"]
    a, b = we["group_ids"]
    assert canonical.game_uid(we["flat_terms"], a, b) == we["from_flat_terms"]
    assert canonical.game_uid(we["wider_config"], a, b) == we["from_a_wider_config"]
    assert we["identical"] is False
    assert we["from_flat_terms"] != we["from_a_wider_config"]


@pytest.mark.parametrize("case", _cases(CANON))
def test_planted_ascii_escaper_hides_on_ascii_and_fails_on_the_rest(case: dict) -> None:
    planted = _planted_escaping_str(case["object"])
    escaped = hashlib.sha256(planted.encode("utf-8")).hexdigest()
    if any(ord(ch) > 127 for ch in case["canonical"]):
        assert planted != case["canonical"] and escaped != case["sha256"]
    else:
        assert planted == case["canonical"] and escaped == case["sha256"]


@pytest.mark.parametrize("case", [pytest.param(c, id=c["note"][:40]) for c in _non_ascii(SEAL)])
def test_planted_ascii_escaper_breaks_the_non_ascii_commit(case: dict) -> None:
    planted = f"{_planted_escaping_str(case['payload'])}|{case['nonce']}"
    assert hashlib.sha256(planted.encode("utf-8")).hexdigest() != case["commit"]
