"""The counted artifacts' filename grammar (`pursuit.kit.artifact_names`).

The expected values are the kit's own parser table (fact sheet C §§1.1-1.3),
re-derived here against `NAME_RE` -- the regex copied verbatim from the
third-party interop kit's `tools/check_artifacts.py:37`. No kit code was
executed to produce them.

Three traps are pinned below because each is silent until a grader or an
opponent reads the directory:

  * an UNPADDED `_g1` parses, and is then refused by the checker's `len(nn) >= 2`
    rule -- so the guarantee that matters is that our writers never emit one;
  * a group id ending in `_g<digits>` is swallowed by the non-greedy `gid`
    group: the file names a sub-game nobody played and a match-level file
    "carries" a suffix. It does not round-trip, and no exception says so;
  * the `links` block advertises the per-sub-game kinds as a TEMPLATE
    (`_g<NN>`), never a real path -- a reader that chases it opens nothing.
"""

from __future__ import annotations

import pytest

from pursuit.kit.artifact_names import (
    MATCH_LEVEL,
    SUB_GAME_LEVEL,
    SUB_GAME_TEMPLATE,
    config_name,
    declaration_name,
    links_block,
    log_name,
    parse_artifact_name,
    result_name,
)

GID = "team-aleph-vs-team-bet"


def test_the_two_level_tuples_partition_the_four_kinds() -> None:
    assert MATCH_LEVEL == ("declaration", "result")
    assert SUB_GAME_LEVEL == ("config", "log")
    assert set(MATCH_LEVEL) & set(SUB_GAME_LEVEL) == set()


@pytest.mark.parametrize("writer", [declaration_name, result_name])
def test_match_level_names_round_trip_with_no_suffix(writer) -> None:
    kind = writer.__name__.removesuffix("_name")
    assert parse_artifact_name(writer(GID)) == (kind, GID, None)


@pytest.mark.parametrize("writer", [config_name, log_name])
@pytest.mark.parametrize("n", [1, 6, 12])
def test_sub_game_names_round_trip_zero_padded(writer, n: int) -> None:
    kind = writer.__name__.removesuffix("_name")
    name = writer(GID, n)
    assert name == f"{kind}_{GID}_g{n:02d}.json"
    parsed = parse_artifact_name(name)
    assert parsed == (kind, GID, f"{n:02d}")
    assert len(parsed[2]) >= 2, "the kit's checker refuses an unpadded _g<N>"


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("declaration_a-vs-b.json", ("declaration", "a-vs-b", None)),
        ("result_a-vs-b.json", ("result", "a-vs-b", None)),
        ("config_a-vs-b_g01.json", ("config", "a-vs-b", "01")),
        ("log_a-vs-b_g06.json", ("log", "a-vs-b", "06")),
        # three digits still satisfy len(nn) >= 2, so the checker accepts it
        ("config_a-vs-b_g001.json", ("config", "a-vs-b", "001")),
        # TRAP 1: unpadded -- parses, then fails the padding check
        ("log_a-vs-b_g1.json", ("log", "a-vs-b", "1")),
        # TRAP 2: a group id ending in _g<digits> is eaten by the suffix
        ("declaration_x_g07.json", ("declaration", "x", "07")),
        # ... but a non-terminal _g12 is safe
        ("result_team_g12-vs-b.json", ("result", "team_g12-vs-b", None)),
    ],
)
def test_parse_matches_the_kit_parser_table(name: str, expected: tuple) -> None:
    assert parse_artifact_name(name) == expected


def test_an_unpadded_suffix_is_refused_by_the_padding_rule_our_writers_obey() -> None:
    _, _, nn = parse_artifact_name("log_a-vs-b_g1.json")
    assert len(nn) < 2, "the shape the kit's checker refuses"
    assert parse_artifact_name(log_name("a-vs-b", 1))[2] == "01"


def test_a_group_id_ending_in_gdigits_breaks_the_round_trip_silently() -> None:
    kind, gid, nn = parse_artifact_name(declaration_name("x_g07"))
    assert (gid, nn) == ("x", "07"), "the id lost its tail to the sub-game suffix"
    assert kind in MATCH_LEVEL and nn is not None, "a match-level file may carry no _g<NN>"


@pytest.mark.parametrize("bad", ["notes.json", "declaration_a-vs-b.txt", "config_.json", ""])
def test_parse_refuses_a_name_outside_the_grammar(bad: str) -> None:
    with pytest.raises(ValueError, match="artifact filename"):
        parse_artifact_name(bad)


@pytest.mark.parametrize("writer", [config_name, log_name])
def test_sub_game_writers_refuse_a_number_that_cannot_be_padded(writer) -> None:
    with pytest.raises(ValueError, match=">= 1"):
        writer(GID, 0)
    with pytest.raises(TypeError, match="must be int"):
        writer(GID, True)
    with pytest.raises(TypeError, match="must be int"):
        writer(GID, "01")


def test_links_block_carries_the_template_not_a_path() -> None:
    links = links_block(GID)
    assert set(links) == {"declaration", "config", "log", "result"}
    assert links["config"] == f"config_{GID}_g{SUB_GAME_TEMPLATE}.json"
    assert links["log"] == f"log_{GID}_g{SUB_GAME_TEMPLATE}.json"
    assert links["declaration"] == declaration_name(GID)
    assert links["result"] == result_name(GID)
    # the template parses as a match-level file of a longer id: it is prose
    assert parse_artifact_name(links["config"]) == ("config", f"{GID}_g{SUB_GAME_TEMPLATE}", None)


def test_links_block_carries_github_only_when_one_is_configured() -> None:
    github = {"team-aleph": {"cop": "https://example.invalid/cop"}}
    assert links_block(GID, github)["github"] == github
    assert "github" not in links_block(GID)
    assert "github" not in links_block(GID, None)
