"""Summaries -> rows -> the two match-level artifacts, checked before they ship.

Split from `report.py` at the 150-line gate; `report` re-exports both public
names, so callers keep one import site.

THE CHECK AT THE END IS THE POINT. `write_series_artifacts` runs our port of
the opponent's own checker over the directory it has just written, and raises
rather than returning a bundle that fails it. The first time a counted report
is checked must not be by the person grading it, and the failure modes are not
subtle-looking after the fact: a uid derived from a wider object than the
signed terms, a total that is not the sum, a series short one sub-game. Each
one is silent from the inside and scores 0 for both teams from the outside.

The configs and logs are NOT written here. They are written as each sub-game
ends -- that is when the sealed chains exist -- and this step needs them
already present, because a bundle missing them is not a set the checker will
pass.
"""

from __future__ import annotations

import json
from pathlib import Path

from pursuit.kit.artifact_schema import sign_group_block
from pursuit.kit.artifacts import ArtifactSet, config_name
from pursuit.kit.bundle_check import validate_bundle
from pursuit.kit.canonical import game_id as derive_game_id
from pursuit.kit.canonical import game_uid as derive_game_uid
from pursuit.kit.consensus import mutual_agreement
from pursuit.kit.report_assemble import series_final, sign_result_file, summary_row

__all__ = ["BundleInvalidError", "assemble_result", "played_terms", "write_series_artifacts"]


def played_terms(directory: Path | str, game_id: str) -> dict:
    """The 14 signed terms AS PLAYED, read back from the series' own config artifact.

    THE REPORTER MUST NOT RE-READ `kit.json`. `game_uid` is derived from the terms,
    and the runbook has a human edit that file between the last sub-game and the send
    -- `protocol` back to `pursuit-v1`, and `setting` back if the arena was negotiated.
    Terms taken from the live file at that moment derive a uid matching nothing the
    series wrote: self-consistent across the two files this step produces, and wrong
    exactly across the cross-team join the opponent checks (kit WARNINGS §2a, D9-8).
    The config artifacts are the record of what the handshake actually agreed.

    Raises
    ------
    FileNotFoundError
        If sub-game 1's config artifact is absent: nothing recorded what was played.
    KeyError
        If that artifact carries no `terms` block.
    """
    path = Path(directory) / config_name(game_id, 1)
    if not path.is_file():
        raise FileNotFoundError(
            f"{path.name} is missing: the terms a report signs are the ones the series "
            f"recorded, never the ones config/<role>/kit.json happens to hold at send time"
        )
    doc = json.loads(path.read_text(encoding="utf-8"))
    if "terms" not in doc:
        raise KeyError(f"{path.name} carries no 'terms' block to sign the report with")
    return doc["terms"]


class BundleInvalidError(RuntimeError):
    """The artifacts we just wrote fail the checker the opponent will run."""


def assemble_result(
    summaries: list[dict], *, groups: tuple, scores: dict, tie_score: int
) -> tuple[list[dict], dict]:
    """`(sub_game rows, final_result)` for one whole series.

    Raises
    ------
    ValueError
        If `groups` is not the two ids every summary names, if the summaries
        disagree about `game_id`, or if their numbers are not exactly
        1..len(summaries) -- a gap or a duplicate is the dropped-game shape.
    UnsettledSubGameError
        If any sub-game's audit exchange never completed.
    """
    pair = tuple(groups)
    if len(pair) != 2:
        raise ValueError(f"a series is between exactly two groups, got {list(pair)}")
    ids = {summary["game_id"] for summary in summaries}
    if len(ids) != 1:
        raise ValueError(f"the sub-game summaries disagree about game_id: {sorted(ids)}")
    for summary in summaries:
        seats = {summary["our_group"], summary["opponent_group"]}
        if seats != set(pair):
            raise ValueError(
                f"sub-game {summary['sub_game_number']} names {sorted(seats)}, "
                f"the series names {sorted(pair)}"
            )
    numbers = sorted(summary["sub_game_number"] for summary in summaries)
    if numbers != list(range(1, len(summaries) + 1)):
        raise ValueError(f"the sub-game numbers are not 1..{len(summaries)}: {numbers}")
    rows = [summary_row(s, scores=scores, game_id=next(iter(ids))) for s in summaries]
    return rows, series_final(rows, pair, tie_score=tie_score)


def write_series_artifacts(
    directory: Path | str,
    summaries: list[dict],
    *,
    groups: tuple,
    group_blocks: list[dict],
    scores: dict,
    tie_score: int,
    terms: dict,
    confirmed: bool,
    league: dict | None = None,
    timezone: str | None = None,
    github: dict | None = None,
    started_at: str | None = None,
    max_tokens_per_game: int | None = None,
) -> list[Path]:
    """Write the declaration and the signed result, then check the whole bundle.

    `terms` is the flat 14-key signed set: the ids are DERIVED from it here, so
    the uid in the files is the one the opponent derives too. `confirmed` has
    no default -- it asserts that the opponent's report carries this same
    settlement digest, which is a claim about someone else's bytes.

    Raises
    ------
    BundleInvalidError
        If the directory does not pass `validate_bundle` once both files are
        written.
    """
    pair = tuple(sorted(groups))
    game_id = derive_game_id(*pair)
    rows, final = assemble_result(summaries, groups=pair, scores=scores, tie_score=tie_score)
    artifacts = ArtifactSet(
        directory, game_id, derive_game_uid(terms, *pair),
        league=league, timezone=timezone, github=github,
    )
    written = [
        artifacts.declaration(
            [sign_group_block(block) for block in group_blocks],
            len(rows),
            started_at=started_at,
            max_tokens_per_game=max_tokens_per_game,
        )
    ]
    scope = {"game_id": game_id, "final_result": final, "sub_games": rows}
    written.append(
        sign_result_file(
            artifacts.result(
                list(pair), rows, final,
                mutual=mutual_agreement(scope, confirmed=confirmed),
            )
        )
    )
    failures = validate_bundle(directory, terms=terms, tie_score=tie_score)
    if failures:
        raise BundleInvalidError(
            "the artifacts just written fail the kit's own checker:\n  "
            + "\n  ".join(failures)
        )
    return written
