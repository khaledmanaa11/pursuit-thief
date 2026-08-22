"""The settlement consensus signature -- the release's SECOND canonical form.

Two independent oracles, both third-party fixtures, neither produced by running
kit code: `tests/unit/kit/vectors/report_consensus.json` (status CORE, both
pinned cases including their `compact_form_sha256` contrast) and the example
bundle's shipped `mutual_agreement.sha256`, which must fall out of the bundle's
own result file and nothing else.

Two independent choices have to be right at once, and getting either wrong
produces a well-formed digest that can never match the opponent's at the exact
moment both sides must agree:

  * SERIALIZATION -- `json.dumps` DEFAULT separators `(", ", ": ")`, the only
    hash in the protocol that is not the compact form. The compact control below
    reproduces the vectors' `compact_form_sha256`, i.e. the wrong-but-plausible
    implementation, and it differs from the signature every time.
  * PREIMAGE -- `{game_id, aggregate(5), sub_games: [rows of 5]}`. `tie` is NOT
    a row key: it lives in the document row and outside the hash. The league
    fields are outside the aggregate, because a game count is each team's own
    unverifiable claim and a per-side value in a shared preimage makes agreement
    impossible.
"""

from __future__ import annotations

import copy
import hashlib
import json

import pytest

from pursuit.kit.consensus import (
    AGGREGATE_KEYS,
    CONSENSUS_KEY,
    ROW_KEYS,
    consensus_scope,
    consensus_signature,
    mutual_agreement,
    result_signature,
    sign_result,
    spaced_str,
    verify_signed_result,
)
from tests.unit.kit.locks_vectors import load_vector
from tests.unit.kit.test_artifacts import bundle_doc

VECTORS = load_vector("report_consensus.json")
RESULT = bundle_doc("result")
BUNDLE_SHA = "f47666a35230d0327f2136cb425a421c2b9035ab8e97b823d4a7943e69a15dbf"


def _cases() -> list:
    return [pytest.param(c, id=(c.get("note") or "case")[:60]) for c in VECTORS["vectors"]]


def _compact_sha(obj: object) -> str:
    """The WRONG serializer: the compact form every other hash here uses."""
    text = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_the_signature_key_is_the_vector_s_byte_for_byte() -> None:
    assert VECTORS["signature_key"] == CONSENSUS_KEY
    assert VECTORS["serialization"]["separators"] == [", ", ": "]


@pytest.mark.parametrize("case", _cases())
def test_consensus_signature_reproduces_the_vector(case: dict) -> None:
    assert consensus_signature(case["report"]) == case["signature"]


@pytest.mark.parametrize("case", _cases())
def test_the_compact_form_control_misses_every_vector(case: dict) -> None:
    assert _compact_sha(case["report"]) == case["compact_form_sha256"]
    assert _compact_sha(case["report"]) != case["signature"]


@pytest.mark.parametrize("case", _cases())
def test_sign_then_insert_matches_the_vector_s_signed_report(case: dict) -> None:
    signed = {**case["report"], CONSENSUS_KEY: case["signature"]}
    assert signed == case["signed_report"]
    assert list(signed)[-1] == CONSENSUS_KEY


def test_spaced_str_keeps_hebrew_raw_and_sorts_keys() -> None:
    text = spaced_str({"ב": 1, "א": [1, 2]})
    assert text == '{"א": [1, 2], "ב": 1}'


@pytest.mark.parametrize("bad", [{"x"}, object(), {"k": {1, 2}}])
def test_spaced_str_refuses_what_json_cannot_serialise(bad: object) -> None:
    with pytest.raises(TypeError):
        spaced_str(bad)


def test_the_scope_is_exactly_three_keys_five_and_five() -> None:
    scope = consensus_scope(RESULT)
    assert list(scope) == ["game_id", "aggregate", "sub_games"]
    assert tuple(scope["aggregate"]) == AGGREGATE_KEYS
    assert len(scope["sub_games"]) == len(RESULT["sub_games"])
    for row in scope["sub_games"]:
        assert tuple(row) == ROW_KEYS
        assert "tie" not in row, "tie is a document field, never a preimage field"


def test_the_league_fields_stay_out_of_the_aggregate() -> None:
    outside = {"games_played_including_this", "first_meeting_between_groups",
               "diversity_reward_applied", "tokens_total_series"}
    assert outside.isdisjoint(consensus_scope(RESULT)["aggregate"])
    assert outside < set(RESULT["final_result"]), "they are in the document, just not signed"


def test_the_bundle_s_shipped_mutual_agreement_falls_out_of_its_own_result() -> None:
    assert RESULT["mutual_agreement"]["sha256"] == BUNDLE_SHA
    assert result_signature(RESULT) == BUNDLE_SHA
    assert consensus_signature(consensus_scope(RESULT)) == BUNDLE_SHA


def test_mutual_agreement_block_matches_the_bundle_and_needs_a_stated_posture() -> None:
    assert mutual_agreement(RESULT, confirmed=True) == RESULT["mutual_agreement"]
    assert mutual_agreement(RESULT, confirmed=False) == {"sha256": BUNDLE_SHA, "confirmed": False}
    with pytest.raises(TypeError, match="confirmed must be bool"):
        mutual_agreement(RESULT, confirmed="yes")


def test_sign_result_inserts_the_hebrew_key_last_and_round_trips() -> None:
    signed = sign_result(RESULT)
    assert list(signed)[-1] == CONSENSUS_KEY
    assert signed[CONSENSUS_KEY] == BUNDLE_SHA
    assert {k: v for k, v in signed.items() if k != CONSENSUS_KEY} == RESULT
    assert verify_signed_result(signed) is True
    assert sign_result(signed) == signed, "a stale signature is dropped, not re-hashed"


def test_verify_rejects_a_tampered_total() -> None:
    signed = sign_result(RESULT)
    forged = copy.deepcopy(signed)
    forged["final_result"]["total_score"]["team-bet"] += 10
    assert verify_signed_result(forged) is False
    row = copy.deepcopy(signed)
    row["sub_games"][0]["winner_group"] = "team-bet"
    assert verify_signed_result(row) is False


def test_a_league_field_moves_the_document_but_not_the_settlement() -> None:
    signed = sign_result(RESULT)
    ours = copy.deepcopy(signed)
    ours["final_result"]["games_played_including_this"]["team-aleph"] = 4
    assert verify_signed_result(ours) is True, "each side's own count is not shared evidence"


@pytest.mark.parametrize(
    ("mutate", "excerpt"),
    [
        (lambda r: r.pop("final_result"), "final_result"),
        (lambda r: r.pop("game_id"), "game_id"),
        (lambda r: r["final_result"].pop("series_tie"), "series_tie"),
        (lambda r: r["sub_games"][2].pop("score"), "sub_games[2]"),
    ],
)
def test_scope_names_the_key_it_is_missing(mutate, excerpt: str) -> None:
    broken = copy.deepcopy(RESULT)
    mutate(broken)
    with pytest.raises(KeyError, match=excerpt.replace("[", r"\[").replace("]", r"\]")):
        consensus_scope(broken)


@pytest.mark.parametrize("bad", [None, ["a"], "result"])
def test_scope_refuses_a_document_of_the_wrong_type(bad: object) -> None:
    with pytest.raises(TypeError, match="must be a dict"):
        consensus_scope(bad)


def test_scope_refuses_sub_games_that_are_not_a_list() -> None:
    broken = {**RESULT, "sub_games": {"1": RESULT["sub_games"][0]}}
    with pytest.raises(TypeError, match="'sub_games' must be list"):
        consensus_scope(broken)


def test_sign_and_verify_refuse_the_wrong_shapes() -> None:
    with pytest.raises(TypeError, match="requires a dict"):
        sign_result([RESULT])
    with pytest.raises(KeyError, match=CONSENSUS_KEY):
        verify_signed_result(RESULT)
    with pytest.raises(TypeError, match="must be str"):
        verify_signed_result({**RESULT, CONSENSUS_KEY: 0})
