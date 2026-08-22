"""One settled sub-game -> one result row; the rows -> the series aggregate.

EVERYTHING IN `final_result`'s AGGREGATE IS DERIVED FROM THE ROWS -- totals are
the sum of the row scores, `sub_games_won` and `ties` are counted off them, and
`tokens_total_series` is the per-row sum. Nothing is declared beside them,
because two teams that agree on the rows then agree on every aggregate by
construction, and that is what makes one settlement digest possible.

THE SERIES TIE AWARD IS ADDITIVE (`series_add`, fact sheet C §3.5): on a level
series the pair's tie score is added into EACH side's total. The book puts the
award at series level on the accumulated score; the kit's reference peer awards
it per sub-game and sums. Both are live in the league, they are invisible until
a series happens to tie, and a pair reading them differently reports the same
match with different numbers -- the rule-35 contradiction. Ours is declared in
the artifact as `tie_score_each`, so the addend is visible to anyone diffing
the two reports rather than hidden inside a total.

THE OPPONENT'S TOKEN COLUMN IS NOT OURS TO KNOW. The row schema needs a
per-group map, so a summary may carry `opponent_tokens` when the opponent
reported its own usage; absent that it is 0, exactly as the kit's own bundle
writes it. Our column is real and comes from the gatekeeper's counters.
"""

from __future__ import annotations

import json
from pathlib import Path

from pursuit.kit.artifact_names import log_name
from pursuit.kit.consensus import sign_result
from pursuit.kit.outcome import Role, is_tie_row, score_for, settled_outcome
from pursuit.kit.report_summary import UnsettledSubGameError

__all__ = ["OPTIONAL_ROW_KEYS", "series_final", "sign_result_file", "summary_row"]

#: Row keys carried only when the summary really knows them. A timestamp or a
#: commit that was not recorded is left ABSENT rather than invented -- the kit's
#: checker tolerates unknown and missing keys, and it does not tolerate a lie.
OPTIONAL_ROW_KEYS = ("started_at", "ended_at")

_TOKEN_KEYS = ("input", "output")
_OPPONENT_TOKENS = "opponent_tokens"


def _number(value: object, label: str) -> int | float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{label} must be a number, got {type(value).__name__!r}")
    return value


def _our_tokens(summary: dict) -> int | float:
    """Our seat's usage for one sub-game: the input and output counters summed."""
    tokens = summary["tokens"]
    if not isinstance(tokens, dict):
        raise TypeError(f"summary 'tokens' must be an object, got {type(tokens).__name__!r}")
    return sum(_number(tokens.get(key, 0), f"tokens.{key}") for key in _TOKEN_KEYS)


def _settlement(summary: dict) -> tuple:
    """`(settled outcome, audits exchanged?, audits clean?)`, or refuse.

    The audit exchange is two-sided: our verdict on their revealed chain
    (`audit`, an `AuditResult.to_wire()`) and whether they submitted one over
    ours (`opponent_audit_present`). One side alone settles nothing.
    """
    audit = summary["audit"]
    if not isinstance(audit, dict):
        raise TypeError(f"summary 'audit' must be an object, got {type(audit).__name__!r}")
    present = (
        bool(audit)
        and not audit.get("skipped", True)
        and bool(summary["opponent_audit_present"])
    )
    passed = present and bool(audit.get("passed"))
    outcome, settled = settled_outcome(summary["outcome"], present, passed)
    if not settled:
        raise UnsettledSubGameError(
            f"sub-game {summary['sub_game_number']} ended '{summary['outcome']}' with no "
            f"audit exchanged (ours present: {bool(audit) and not audit.get('skipped', True)}, "
            f"theirs: {bool(summary['opponent_audit_present'])}), so it is NOT settled and "
            f"the series emits no result artifact"
        )
    return outcome, present, passed


def summary_row(summary: dict, *, scores: dict, game_id: str) -> dict:
    """The result artifact's row for one settled sub-game."""
    number = summary["sub_game_number"]
    ours, theirs = summary["our_group"], summary["opponent_group"]
    role = Role(summary["our_role"])
    outcome, present, passed = _settlement(summary)
    score_us = score_for(scores, outcome, role)
    score_them = score_for(scores, outcome, role.other)
    winner = ours if score_us > score_them else (theirs if score_them > score_us else None)
    row = {
        "sub_game_number": number,
        "roles": {ours: role.value, theirs: role.other.value},
        "result": outcome.value,
        "winner_group": winner,
        "tie": is_tie_row(outcome, score_us, score_them),
        "steps": _number(summary["steps"], "summary 'steps'"),
        "tokens": {
            ours: _our_tokens(summary),
            theirs: _number(summary.get(_OPPONENT_TOKENS, 0), f"summary {_OPPONENT_TOKENS!r}"),
        },
        "score": {ours: score_us, theirs: score_them},
        "log_files": {ours: log_name(game_id, number), theirs: log_name(game_id, number)},
        "audit": {"log_verified": passed, "tampered": present and not passed},
    }
    for key in OPTIONAL_ROW_KEYS:
        if summary.get(key) is not None:
            row[key] = summary[key]
    if summary.get("github_commit"):
        row["github_commit"] = {ours: summary["github_commit"]}
    return row


def series_final(rows: list[dict], groups: tuple, *, tie_score: int) -> dict:
    """The whole `final_result` aggregate, derived from the rows.

    The league fields (`games_played_including_this`,
    `first_meeting_between_groups`, `diversity_reward_applied`) are NOT here.
    They are posture claims a human makes about counted play, and a default
    would be a false declaration under App. E rules 37-38.

    Raises
    ------
    ValueError
        If `groups` is not exactly two ids, or there are no rows.
    TypeError
        If `tie_score` is not an int.
    """
    if len(groups) != 2:
        raise ValueError(f"a series is between exactly two groups, got {list(groups)}")
    if isinstance(tie_score, bool) or not isinstance(tie_score, int):
        raise TypeError(f"tie_score must be int, got {type(tie_score).__name__!r}")
    if not rows:
        raise ValueError("a series aggregate needs at least one sub-game row")
    first, second = groups
    totals = {group: sum(row["score"][group] for row in rows) for group in groups}
    series_tie = totals[first] == totals[second]
    return {
        "total_score": (
            {g: v + tie_score for g, v in totals.items()} if series_tie else dict(totals)
        ),
        "sub_games_won": {
            group: sum(1 for row in rows if row["winner_group"] == group) for group in groups
        },
        "ties": sum(1 for row in rows if row["tie"]),
        "winner_group": None if series_tie else max(totals, key=lambda g: totals[g]),
        "series_tie": series_tie,
        "tie_score_each": tie_score if series_tie else None,
        "tokens_total_series": {
            group: sum(row["tokens"][group] for row in rows) for group in groups
        },
    }


def sign_result_file(path: Path | str) -> Path:
    """Re-write a written result artifact carrying its settlement signature.

    Sign-then-insert happens over the trimmed consensus scope, so the key never
    contaminates its own preimage. Re-serialized with the artifact byte
    convention (`indent=2`, raw UTF-8, LF): the EMAILED bytes are the compact
    canonical form and are produced separately, never from this file's text.
    """
    file = Path(path)
    doc = json.loads(file.read_text(encoding="utf-8"))
    file.write_text(
        json.dumps(sign_result(doc), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return file
