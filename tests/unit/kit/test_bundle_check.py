"""`validate_bundle` against the pinned bundle, and against it broken.

THE HAPPY PATH IS THE STRONGEST ASSERTION IN THIS FILE. The bundle it passes
is not ours: it is the league kit's own published example, copied byte for
byte, so a port that drifted from the kit's checker would refuse the very
artifacts the kit ships as correct.

Every other test breaks exactly one thing. That is deliberate -- a bundle is a
web of derived numbers and a careless edit fails six checks at once, proving
only that something is wrong. The mutations here repair what they disturb, so
each one pins the check named in its own test.

Set composition, filenames and the ids live here; the result's internal
arithmetic lives in `test_bundle_check_rows.py`.
"""

from __future__ import annotations

import json

import pytest

from pursuit.kit.bundle_check import validate_bundle
from pursuit.kit.canonical import game_uid
from tests.unit.kit.bundle_fixtures import (
    DECLARATION,
    FIRST_CONFIG,
    FIXTURE_DIR,
    GROUPS,
    RESULT,
    copy_bundle,
    edit_result,
    load,
    signed_terms,
    store,
)


def test_the_kits_own_published_bundle_passes_every_check():
    assert validate_bundle(FIXTURE_DIR) == []


def test_it_passes_when_the_signed_terms_are_supplied_too():
    """With `terms` the uid is RE-DERIVED, not merely shown consistent."""
    assert validate_bundle(FIXTURE_DIR, terms=signed_terms()) == []


def test_a_directory_that_is_not_one_is_a_verdict_not_a_crash(tmp_path):
    failures = validate_bundle(tmp_path / "nowhere")
    assert len(failures) == 1
    assert "not a directory" in failures[0]


def test_an_empty_directory_says_so_and_names_the_expected_files(tmp_path):
    failures = validate_bundle(tmp_path)
    assert any("no artifacts found" in line for line in failures)


def test_a_sub_game_file_without_zero_padding_is_refused(tmp_path):
    """`_g1` parses and is still a bundle nobody can join."""
    bundle = copy_bundle(tmp_path / "set")
    (bundle / FIRST_CONFIG).rename(bundle / FIRST_CONFIG.replace("_g01", "_g1"))
    failures = validate_bundle(bundle)
    assert len(failures) == 1
    assert "zero-padded" in failures[0]


def test_a_file_renamed_out_of_the_grammar_leaves_the_set_incomplete(tmp_path):
    bundle = copy_bundle(tmp_path / "set")
    for path in bundle.glob("config_*.json"):
        path.rename(bundle / f"notes-{path.name}")
    failures = validate_bundle(bundle)
    assert failures == ["expected at least one config artifact, found none (this checker "
                        "reads ONE FLAT directory; sub-directories are archives, not part "
                        "of the set)"]


def test_two_declarations_are_refused(tmp_path):
    bundle = copy_bundle(tmp_path / "set")
    doc = load(bundle, DECLARATION)
    store(bundle, DECLARATION.replace("team-aleph", "team-alephx"), doc)
    assert any("exactly one declaration" in line for line in validate_bundle(bundle))


def test_a_filename_that_disagrees_with_the_id_inside_it_is_refused(tmp_path):
    bundle = copy_bundle(tmp_path / "set")
    (bundle / RESULT).rename(bundle / "result_other-vs-team-bet.json")
    failures = validate_bundle(bundle)
    assert len(failures) == 1
    assert "the filename says game_id" in failures[0]


def test_one_mismatched_game_uid_zeroes_the_bundle(tmp_path):
    """The loud failure: the uid is the only key joining the four files."""
    bundle = copy_bundle(tmp_path / "set")
    edit_result(bundle, lambda doc: doc.update(
        {"game_uid": "2f0c25a9-0000-4000-8000-000000000000"}
    ))
    failures = validate_bundle(bundle)
    assert len(failures) == 1
    assert "different game_uid values" in failures[0]
    assert "rule 35" in failures[0]


def test_a_uid_that_is_consistent_and_wrongly_derived_needs_the_terms(tmp_path):
    """The QUIET failure, and the whole reason `--terms` exists.

    A uid derived from a WIDER object than the flat negotiated terms is
    deterministic and identical in all fourteen files, so it joins them
    perfectly and fails only against the opponent. A bundle carrying its own
    14-key `terms` inline still catches it -- which is why the config artifact
    carries them -- and a bundle without them needs the caller's copy.
    """
    bundle = copy_bundle(tmp_path / "set")
    wider = {**signed_terms(), "network": {"my_port": 8801}}
    wrong = game_uid(wider, *GROUPS)
    for path in bundle.glob("*.json"):
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc["game_uid"] = wrong
        store(bundle, path.name, doc)
    assert any("does not DERIVE" in line for line in validate_bundle(bundle))
    for path in sorted(bundle.glob("config_*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc.pop("terms")
        store(bundle, path.name, doc)
    assert validate_bundle(bundle) == [], "with no terms anywhere it only looks consistent"
    failures = validate_bundle(bundle, terms=signed_terms())
    assert len(failures) == 1
    assert "does not DERIVE" in failures[0]


def test_a_malformed_uid_is_named_rather_than_crashing(tmp_path):
    bundle = copy_bundle(tmp_path / "set")
    for path in sorted(bundle.glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc["game_uid"] = "not-a-uuid"
        store(bundle, path.name, doc)
    assert any("well-formed UUID" in line for line in validate_bundle(bundle))


def test_a_self_first_game_id_is_refused(tmp_path):
    """`<us>-vs-<them>` gives each side a different id and no join at all."""
    bundle = copy_bundle(tmp_path / "set")
    wrong = "team-bet-vs-team-aleph"
    for path in sorted(bundle.glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc["game_id"] = wrong
        store(bundle, path.name.replace("team-aleph-vs-team-bet", wrong), doc)
        path.unlink()
    assert any("SORTED pair" in line for line in validate_bundle(bundle))


def test_a_missing_required_key_is_named(tmp_path):
    bundle = copy_bundle(tmp_path / "set")
    edit_result(bundle, lambda doc: doc.pop("groups"))
    assert any("required keys missing ['groups']" in line for line in validate_bundle(bundle))


def test_a_file_that_is_not_readable_json_is_a_failure_not_an_exception(tmp_path):
    bundle = copy_bundle(tmp_path / "set")
    (bundle / RESULT).write_text("{ not json", encoding="utf-8")
    failures = validate_bundle(bundle)
    assert any("not readable UTF-8 JSON" in line for line in failures)


@pytest.mark.parametrize("payload", ["[]", '"a string"'])
def test_an_artifact_that_is_not_an_object_is_named(tmp_path, payload):
    bundle = copy_bundle(tmp_path / "set")
    (bundle / RESULT).write_text(payload, encoding="utf-8")
    assert any("must hold a JSON object" in line for line in validate_bundle(bundle))
