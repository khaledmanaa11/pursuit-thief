"""The per-sub-game summary file, and the refusal that guards a series report.

Each sub-game leaves ONE summary behind it, written by the series runner as the
game settles:

    <artifact_dir>/<game_id>/subgame_NN.json

THE REFUSAL IS THE POINT OF THIS MODULE. `load_series` requires every one of
the declared sub-games to be present before anything is assembled. A report
that quietly drops a sub-game keeps every aggregate internally consistent --
totals sum, wins count, the tie identity holds -- so neither our own checker
nor the opponent's can see it from one side; only the cross-team join can, and
by then it is a rule-35 contradiction that scores 0 for BOTH teams. Refusing
early costs an evening; reporting a short series costs the series.
"""

from __future__ import annotations

import json
from pathlib import Path

__all__ = [
    "SUMMARY_KEYS",
    "IncompleteSeries",
    "UnsettledSubGameError",
    "load_series",
    "read_summary",
    "series_commit",
    "summary_name",
]

#: Every key a sub-game summary must carry. `tokens` is OUR seat's usage
#: (`{"input": ..., "output": ...}`); `audit` is our `AuditResult.to_wire()`
#: over the opponent's revealed chain and `opponent_audit_present` says whether
#: they audited ours -- together they decide whether the sub-game SETTLED.
SUMMARY_KEYS = (
    "sub_game_number",
    "game_id",
    "game_uid",
    "our_group",
    "opponent_group",
    "our_role",
    "outcome",
    "steps",
    "audit",
    "opponent_audit_present",
    "tokens",
    "records",
    "opponent_records_count",
    "note",
)

_STEM = "subgame"


class IncompleteSeries(RuntimeError):  # noqa: N818 -- name fixed by the KIT-CONTRACTS §3 REPORT contract
    """A series is missing at least one sub-game summary, so nothing is reported."""


class UnsettledSubGameError(RuntimeError):
    """A played sub-game whose audit exchange never completed.

    The kit's settlement rule: a played outcome with no audit exchanged is NOT
    settled, and a series holding one emits no result artifact at all.
    """


def summary_name(number: int) -> str:
    """`subgame_NN.json`, zero-padded like every other per-sub-game name."""
    if isinstance(number, bool) or not isinstance(number, int):
        raise TypeError(f"sub-game number must be int, got {type(number).__name__!r}")
    if number < 1:
        raise ValueError(f"sub-game numbers start at 1, got {number}")
    return f"{_STEM}_{number:02d}.json"


def read_summary(path: Path | str, number: int) -> dict:
    """Read and shape-check one summary, or fail loud naming what is wrong.

    Raises
    ------
    TypeError
        If the file does not hold a JSON object.
    KeyError
        If any key of `SUMMARY_KEYS` is missing.
    ValueError
        If the summary numbers itself as some other sub-game, or the file is
        not readable UTF-8 JSON.
    """
    file = Path(path)
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError(f"{file.name} is not readable UTF-8 JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise TypeError(f"{file.name} must hold a JSON object, got {type(data).__name__!r}")
    missing = [key for key in SUMMARY_KEYS if key not in data]
    if missing:
        raise KeyError(f"{file.name} is missing required summary key(s) {missing}")
    if data["sub_game_number"] != number:
        raise ValueError(
            f"{file.name} numbers itself {data['sub_game_number']!r}, not {number}"
        )
    return data


def load_series(directory: Path | str, num_games: int) -> list[dict]:
    """Every sub-game summary of one series, in order, or refuse.

    Raises
    ------
    ValueError
        If `num_games` is not a positive int.
    IncompleteSeries
        If any of the `num_games` summaries is absent -- naming the missing
        numbers, because "which game is missing" is the first thing its
        operator needs.
    """
    if isinstance(num_games, bool) or not isinstance(num_games, int) or num_games < 1:
        raise ValueError(f"num_games must be a positive int, got {num_games!r}")
    root = Path(directory)
    summaries: list[dict] = []
    missing: list[int] = []
    for number in range(1, num_games + 1):
        path = root / summary_name(number)
        if not path.is_file():
            missing.append(number)
            continue
        summaries.append(read_summary(path, number))
    if missing:
        raise IncompleteSeries(
            f"{root} holds {len(summaries)} of {num_games} sub-game summaries; "
            f"missing {missing}. A report that drops a sub-game is internally consistent "
            f"and contradicts the opponent's, which scores 0 for BOTH teams (App. E "
            f"rule 35), so nothing is assembled from a short series"
        )
    return summaries


def series_commit(summaries: list[dict]) -> str:
    """The one commit hash the whole series ran under (rule 53).

    Reused from the summaries, never re-derived: the hash that matters is the
    one the games actually ran under, and re-reading HEAD at report time would
    record whatever was committed since.

    Raises
    ------
    ValueError
        If no summary declares one, or two of them disagree.
    """
    commits = sorted({s["github_commit"] for s in summaries if s.get("github_commit")})
    if not commits:
        raise ValueError(
            "no sub-game summary carries a 'github_commit'; rule 53 binds the commit the "
            "game actually ran under, and it is not invented here"
        )
    if len(commits) > 1:
        raise ValueError(f"the sub-game summaries disagree about the commit hash: {commits}")
    return commits[0]
