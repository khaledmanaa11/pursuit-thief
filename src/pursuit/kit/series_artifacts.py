"""What one settled sub-game leaves on disk: a summary, a config and a log.

Three files per sub-game, written as it settles rather than at report time, because the
sub-game is the only moment the sealed chains, the audit verdict and the token counters all
exist together:

* `subgame_NN.json` -- OUR OWN record, the input `kit/report.py` assembles the series from.
  Its keys are `report_summary.SUMMARY_KEYS` and nothing may be missing, because the reporter
  refuses a short or holed series rather than emitting a report that quietly drops a game.
* `config_<game_id>_gNN.json` and `log_<game_id>_gNN.json` -- the counted submission
  artifacts, written through `ArtifactSet` so the filename grammar and the schemas stay owned
  by one module.

THE SUMMARY CARRIES THE PLAYED OUTCOME, THE LOG CARRIES THE SETTLED ONE. That is not a
disagreement, it is the settlement rule holding its shape: `report_assemble` re-derives
settlement from the played outcome plus the audit evidence beside it (`audit` and
`opponent_audit_present`), so a summary that had already collapsed a failed audit into
`tamper_forfeit` would be re-collapsed and the evidence trail would end here instead of in the
report. The log artifact is the human-facing account of the finished sub-game and states the
outcome that stands.

`opponent_audit_present` IS A CLAIM WE CAN ACTUALLY MAKE. It records that the opponent's
`submit_audit` accepted our reveal -- the `{"ok": true}` this wire answers with, which is the
only evidence it offers. It is not a claim that they verified anything; nothing on this wire
could tell us that, and inventing it would be a false statement inside a counted report.
"""

from __future__ import annotations

import json
from pathlib import Path

from pursuit.kit.artifacts import ArtifactSet
from pursuit.kit.outcome import Outcome, Role
from pursuit.kit.report_summary import summary_name
from pursuit.security.step0_collect import _git_commit_hash

__all__ = ["head_commit", "log_summary", "subgame_summary", "token_columns", "write_sub_game"]

#: `HintBridge.token_usage()` key -> the per-group column name a result row carries.
TOKEN_COLUMNS = {"input_tokens": "input", "output_tokens": "output"}


def head_commit() -> str:
    """`git rev-parse HEAD` -- the commit rule 53 binds this series to.

    Delegates to the probe `pursuit.security.step0_collect` already owns rather than shelling
    out a second time (the `kit/records_spec.py` precedent), and raises loudly on failure:
    a blank commit in a counted artifact is a hole, not a value.
    """
    return _git_commit_hash()


def token_columns(usage: dict) -> dict:
    """The gatekeeper's own counters as the result row's `{input, output}` pair.

    Raises TypeError when *usage* is not a mapping -- a fabricated zero would understate our
    own consumption in a report the league reads.
    """
    if not isinstance(usage, dict):
        raise TypeError(f"token usage must be a dict, got {type(usage).__name__!r}")
    return {column: usage.get(key, 0) or 0 for key, column in TOKEN_COLUMNS.items()}


def subgame_summary(*, n: int, game_id: str, game_uid: str, our_group: str, opponent_group: str,
                    role: Role | str, outcome: Outcome | str, steps: int, audit: dict,
                    opponent_audit_present: bool, tokens: dict, records: list[dict],
                    opponent_records_count: int, note: str = "",
                    github_commit: str | None = None) -> dict:
    """One sub-game summary, carrying every key `report_summary.SUMMARY_KEYS` requires."""
    summary = {
        "sub_game_number": int(n),
        "game_id": game_id,
        "game_uid": game_uid,
        "our_group": our_group,
        "opponent_group": opponent_group,
        "our_role": Role(role).value,
        "outcome": Outcome(outcome).value,
        "steps": int(steps),
        "audit": dict(audit),
        "opponent_audit_present": bool(opponent_audit_present),
        "tokens": dict(tokens),
        "records": list(records),
        "opponent_records_count": int(opponent_records_count),
        "note": note,
    }
    if github_commit:
        summary["github_commit"] = github_commit
    return summary


def log_summary(summary: dict, settled: Outcome | str) -> dict:
    """The log artifact's own summary block: the kit's six keys, settled outcome included."""
    return {
        "sub_game_number": summary["sub_game_number"],
        "group_id": summary["our_group"],
        "role": summary["our_role"],
        "result": Outcome(settled).value,
        "steps": summary["steps"],
        "audit": dict(summary["audit"]),
    }


def write_summary(directory: Path | str, summary: dict) -> Path:
    """Write `subgame_NN.json` with the artifact byte convention (indent 2, raw UTF-8, LF)."""
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=True)
    path = root / summary_name(summary["sub_game_number"])
    path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
                    encoding="utf-8", newline="\n")
    return path


def write_sub_game(directory: Path | str, summary: dict, *, settled: Outcome | str, terms: dict,
                   opponent_records: list[dict]) -> tuple[Path, Path, Path]:
    """Write the three files one settled sub-game leaves behind, in that order.

    Returns `(summary, config, log)`. The `ArtifactSet` is built per call from the summary's
    own `game_id`/`game_uid`, so nothing here can name a match differently from the file that
    the reporter later joins on.
    """
    written = ArtifactSet(directory, summary["game_id"], summary["game_uid"])
    number = summary["sub_game_number"]
    return (
        write_summary(directory, summary),
        written.config(number, terms),
        written.log(number, log_summary(summary, settled), summary["records"],
                    list(opponent_records)),
    )
