"""`ArtifactSet` writes the four counted artifacts in the kit's own shapes.

The oracle is `tests/unit/kit/fixtures/pairing-artifacts/` -- a verbatim copy of
the third-party interop kit's `examples/pairing-artifacts/` bundle
(https://github.com/Imreec/copthief-league-protocol). It is a fixture, not our
numbers: nothing under it may be edited to make a test pass, and no kit code was
executed to produce it.

Each writer is fed the fixture's OWN inputs and the output compared to the
fixture file. KEY SETS are asserted exactly -- a missing key is a file the
grader's checker rejects and an extra key is a claim we did not mean to make --
while `_schema` VALUES are deliberately ours (see `pursuit.kit.artifact_schema`
for why copying the kit's prose would ship two false posture claims).

`bundle_doc` lives here rather than in a conftest because two sibling modules
need one loader and this is the module named for the bundle.
"""

from __future__ import annotations

import json
import pathlib

import pytest

from pursuit.kit import artifact_names
from pursuit.kit.artifacts import SCHEMA_VERSION, ArtifactSet, parse_artifact_name

BUNDLE = pathlib.Path(__file__).parent / "fixtures" / "pairing-artifacts"
GAME_ID = "team-aleph-vs-team-bet"


def bundle_doc(kind: str, n: int | None = None) -> dict:
    """One file of the pinned example bundle, by kind and sub-game number."""
    suffix = "" if n is None else f"_g{n:02d}"
    path = BUNDLE / f"{kind}_{GAME_ID}{suffix}.json"
    return json.loads(path.read_text(encoding="utf-8"))


DECL = bundle_doc("declaration")
CONFIG = bundle_doc("config", 1)
LOG = bundle_doc("log", 1)
RESULT = bundle_doc("result")


@pytest.fixture
def arti(tmp_path: pathlib.Path) -> ArtifactSet:
    """A set configured exactly as the bundle's emitter was."""
    return ArtifactSet(tmp_path / "kit" / GAME_ID, GAME_ID, DECL["game_uid"],
                       league=DECL["league"], timezone=DECL["timezone"],
                       github=DECL["links"]["github"])


def _written(path: pathlib.Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_declaration_matches_the_fixture_key_for_key(arti: ArtifactSet) -> None:
    groups = [DECL["groups"]["group_1"], DECL["groups"]["group_2"]]
    path = arti.declaration(groups, DECL["num_sub_games"],
                            started_at=DECL["game_started_at"],
                            max_tokens_per_game=DECL["max_tokens_per_game"])
    doc = _written(path)
    assert path.name == f"declaration_{GAME_ID}.json"
    assert set(doc) == set(DECL)
    assert doc["groups"] == DECL["groups"], "groups is a MAP in the declaration"
    assert doc["links"] == DECL["links"]
    assert (doc["league"], doc["schema_version"]) == (DECL["league"], SCHEMA_VERSION)
    assert doc["declaration_type"] == "pre_game_declaration"


def test_config_matches_the_fixture_and_reproduces_its_digest(arti: ArtifactSet) -> None:
    path = arti.config(1, CONFIG["terms"])
    doc = _written(path)
    assert path.name == f"config_{GAME_ID}_g01.json"
    assert set(doc) == set(CONFIG)
    assert len(doc["terms"]) == 14, "the flat 14-key negotiated set, inline"
    assert doc["terms"] == CONFIG["terms"]
    assert doc["config_sha256"] == CONFIG["config_sha256"]


def test_log_carries_both_sealed_chains(arti: ArtifactSet) -> None:
    path = arti.log(1, LOG["summary"], LOG["records"], LOG["opponent_records"])
    doc = _written(path)
    assert path.name == f"log_{GAME_ID}_g01.json"
    assert set(doc) == set(LOG)
    assert doc["summary"] == LOG["summary"]
    assert doc["records"] == LOG["records"]
    assert doc["opponent_records"] == LOG["opponent_records"], "half a file certifies nothing"


def test_result_matches_the_fixture_and_derives_num_sub_games(arti: ArtifactSet) -> None:
    path = arti.result(RESULT["groups"], RESULT["sub_games"], RESULT["final_result"],
                       mutual=RESULT["mutual_agreement"])
    doc = _written(path)
    assert path.name == f"result_{GAME_ID}.json"
    assert set(doc) == set(RESULT)
    assert doc["groups"] == RESULT["groups"], "groups is a LIST of ids in the result"
    assert doc["num_sub_games"] == len(RESULT["sub_games"]) == RESULT["num_sub_games"]
    assert doc["final_result"] == RESULT["final_result"]
    assert doc["mutual_agreement"] == RESULT["mutual_agreement"]


def test_result_accepts_group_blocks_and_reduces_them_to_ids(arti: ArtifactSet) -> None:
    blocks = [DECL["groups"]["group_1"], DECL["groups"]["group_2"]]
    doc = _written(arti.result(blocks, RESULT["sub_games"], RESULT["final_result"]))
    assert doc["groups"] == RESULT["groups"]
    assert "mutual_agreement" not in doc, "a side that cannot settle yet declares nothing"


def test_bytes_are_lf_utf8_and_the_directory_is_created(arti: ArtifactSet) -> None:
    path = arti.log(2, bundle_doc("log", 2)["summary"], bundle_doc("log", 2)["records"], [])
    raw = path.read_bytes()
    assert arti.dir.is_dir() and raw.endswith(b"\n")
    assert b"\r\n" not in raw, "CRLF would change the file every other platform reads"
    assert "אני בדרך צפונה" in raw.decode("utf-8"), "Hebrew rides raw, never \\uXXXX"


def test_optional_headers_are_absent_rather_than_invented(tmp_path: pathlib.Path) -> None:
    bare = ArtifactSet(tmp_path, GAME_ID, DECL["game_uid"])
    doc = _written(bare.config(1, CONFIG["terms"]))
    assert "league" not in doc, "a defaulted posture is a false declaration (rules 37-38)"
    assert "github" not in doc["links"]
    decl = _written(bare.declaration([{"group_id": "a"}, {"group_id": "b"}], 6))
    assert {"timezone", "game_started_at", "max_tokens_per_game"}.isdisjoint(decl)


@pytest.mark.parametrize("groups", [[], [{"group_id": "a"}], [{}, {}, {}]])
def test_declaration_refuses_anything_but_two_groups(arti: ArtifactSet, groups: list) -> None:
    with pytest.raises(ValueError, match="exactly two groups"):
        arti.declaration(groups, 6)


@pytest.mark.parametrize("writer", ["config", "log"])
def test_sub_game_writers_refuse_an_unpaddable_number(arti: ArtifactSet, writer: str) -> None:
    call = arti.config if writer == "config" else arti.log
    args = (CONFIG["terms"],) if writer == "config" else ({}, [], [])
    with pytest.raises(TypeError, match="must be int"):
        call("1", *args)


def test_the_grammar_is_re_exported_so_callers_have_one_import_site() -> None:
    assert parse_artifact_name is artifact_names.parse_artifact_name
