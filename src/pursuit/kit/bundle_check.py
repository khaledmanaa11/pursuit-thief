"""`validate_bundle` -- the kit's artifact checker, as a library call.

A port of `tools/check_artifacts.py`'s single-directory run (fact sheet C
§7.1). The kit ships it as a CLI that prints PASS/FAIL lines and exits 0 or 1;
this returns the FAILURE LINES INSTEAD, so the series writer can refuse to mail
a report its own checker would fail. An empty list is the pass.

SCOPE IS ONE FLAT DIRECTORY, top level only, exactly as the kit's is. Sweeping
sub-directories reads an archived series -- the layout the league playbook
itself prescribes -- as a live rule-35 dispute, which is the scariest verdict
at the one moment it would be believed. Archives are history, not disputes;
point the checker at an archived directory to check it.

WHAT THIS CANNOT SEE (fact sheet C §7.4): it never opens a sealed payload, so
a log whose records contradict its own summary passes here. Re-hashing the
sealed chains is `pursuit.kit.audit`'s job, and the two are companions, not
substitutes.

The cross-team JOIN -- the check neither team can run alone -- is deliberately
absent: it needs the opponent's directory, and by the time we have that the
kit's own CLI can be run against both by a human.
"""

from __future__ import annotations

import json
from pathlib import Path

from pursuit.kit.artifact_names import parse_artifact_name
from pursuit.kit.bundle_check_ids import (
    Artifact,
    check_composition,
    check_derivation,
    check_ids,
    group_ids,
)
from pursuit.kit.bundle_report import Report
from pursuit.kit.bundle_result_check import check_result
from pursuit.kit.bundle_totals_check import row_totals

__all__ = ["REQUIRED", "Artifact", "group_ids", "row_totals", "validate_bundle"]

#: Required keys per kind (`tools/check_artifacts.py:40-45`). Unknown keys are
#: tolerated on purpose -- the same forward-compatible stance the wire layer
#: takes, because a peer may legitimately carry more than we know about.
REQUIRED = {
    "declaration": {"game_id", "game_uid", "groups", "num_sub_games"},
    "config": {"game_id", "game_uid", "sub_game_number"},
    "log": {"game_id", "game_uid", "summary", "records"},
    "result": {
        "game_id", "game_uid", "groups", "num_sub_games", "sub_games", "final_result",
    },
}


def _collect(root: Path, report: Report) -> dict[str, list[Artifact]]:
    """Parse every artifact-named `*.json` at the directory's top level.

    A file whose name is outside the grammar is SKIPPED, not failed: a
    directory may hold notes and scratch files, and the set composition check
    is what notices that the kind they should have been is missing.
    """
    found: dict[str, list[Artifact]] = {kind: [] for kind in REQUIRED}
    for path in sorted(root.glob("*.json")):
        try:
            kind, _, nn = parse_artifact_name(path.name)
        except ValueError:
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            report.check(False, f"{path.name} is not readable UTF-8 JSON: {exc}")
            continue
        if not isinstance(data, dict):
            report.check(
                False,
                f"{path.name} must hold a JSON object, got {type(data).__name__}",
            )
            continue
        found[kind].append(Artifact(path.name, kind, nn, data))
    return found


def validate_bundle(
    directory: Path | str, *, terms: dict | None = None, tie_score: int | None = None
) -> list[str]:
    """Check one flat directory of counted artifacts; return the failures.

    Parameters
    ----------
    directory:
        The flat directory holding one match's declaration, configs, logs and
        result.
    terms:
        The flat 14-key signed terms, so the `game_uid` can be RE-DERIVED
        rather than merely shown consistent -- the only check that catches a
        uid derived from a wider object than the negotiated terms. When None,
        an inline 14-key `terms` block from the bundle itself is used if there
        is one, and otherwise the derivation check is skipped.
    tie_score:
        The pair's agreed series-tie award, which a coherent series tie may add
        into each side's `total_score`. No default and no literal: the value is
        a configured game parameter (`pursuit.kit.outcome.tie_score`), and
        when it is not supplied the result's own `tie_score_each` is used, or
        failing that any equal positive delta on both sides is accepted rather
        than telling an honestly tied pair not to report.

    Returns
    -------
    list[str]
        One line per failed check, in check order. Empty means the bundle
        passes every check this library can run alone.
    """
    root = Path(directory)
    report = Report()
    if not root.is_dir():
        return [f"not a directory: {root}"]
    found = _collect(root, report)
    artifacts = [art for items in found.values() for art in items]
    if not artifacts:
        report.check(
            False,
            f"no artifacts found in {root} -- expected declaration_<game_id>.json and "
            f"friends (book App. F table 20). This checker reads ONE FLAT directory: if "
            f"the files are one level down, point it at that directory",
        )
        return report.failures
    check_composition(found, report)
    check_ids(artifacts, found, report)
    for art in artifacts:
        missing = sorted(REQUIRED[art.kind] - set(art.data))
        report.check(not missing, f"{art.name}: required keys missing {missing}")
    if found["result"]:
        declaration = found["declaration"][0].data if found["declaration"] else None
        logged = {int(art.nn) for art in found["log"] if art.nn and art.nn.isdigit()}
        check_result(
            found["result"][0].data, declaration, logged, report, tie_score=tie_score
        )
    check_derivation(artifacts, found, report, terms)
    return report.failures
