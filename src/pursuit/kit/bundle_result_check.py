"""Does the emailed result agree with itself? (fact sheet C §7.1, §2.4.)

The result is the only artifact anyone mails, and every number in it is
DERIVED from the sub-game rows rather than declared beside them: totals are the
sum of the row scores, `sub_games_won` and `ties` are counted off the rows, and
`tokens_total_series` is the per-row sum. So a report can be checked against
itself, and a row set that agrees between two teams forces every aggregate to
agree too.

THE TIE ALLOWANCE IS THE ONE PLACE A DECLARED TOTAL MAY EXCEED THE SUM. On a
COHERENT series tie -- `series_tie` true, all totals equal, `winner_group`
null -- the pair's tie award is added into each side's total (kit's documented
`series_add` reading, fact sheet C §3.5). The addend itself is never a literal
here: it comes from the caller's configured `tie_score`, or from the result's
own `tie_score_each`, or -- failing both -- an equal, positive delta on both
sides is accepted rather than telling an honestly tied pair not to report.
"""

from __future__ import annotations

from pursuit.kit.bundle_league_check import check_league_fields
from pursuit.kit.bundle_report import Report, numeric_map
from pursuit.kit.bundle_totals_check import check_totals

__all__ = ["check_result"]


def _well_formed(row: dict) -> bool:
    """A row numbers itself with an int and scores with a per-group number map."""
    number = row.get("sub_game_number")
    numbered = isinstance(number, int) and not isinstance(number, bool)
    scored = "score" not in row or numeric_map(row.get("score"))
    return numbered and scored


def _check_rows(subs: list[dict], report: Report) -> bool:
    """Row shape, then each row's `tie` flag and `winner_group` against its scores."""
    bad = [row for row in subs if not _well_formed(row)]
    if subs and not report.check(
        not bad,
        f"result: {len(bad)} sub-game row(s) do not number themselves with an integer and "
        f"score with a per-group map of numbers; first {bad[0] if bad else None!r}",
    ):
        return False
    for row in subs:
        if not numeric_map(row.get("score")):
            continue
        values = set(row["score"].values())
        levelled = len(values) == 1
        number = row.get("sub_game_number")
        if "tie" in row:
            report.check(
                bool(row["tie"]) == (levelled and values != {0}),
                f"result: sub-game {number}'s tie flag is {row['tie']!r} beside scores "
                f"{row['score']} -- a zeroed row is a sanction credited to nobody, never a tie",
            )
        if "winner_group" in row:
            expected = None if levelled else max(row["score"], key=lambda g: row["score"][g])
            report.check(
                row["winner_group"] == expected,
                f"result: sub-game {number} names winner_group {row['winner_group']!r} "
                f"beside scores {row['score']}",
            )
    return True


def check_result(
    result: dict,
    declaration: dict | None,
    logged: set[int],
    report: Report,
    *,
    tie_score: int | None = None,
) -> None:
    """Every §7.1 check that reads the result artifact."""
    raw = result.get("sub_games")
    if "sub_games" in result:
        report.check(
            isinstance(raw, list) and all(isinstance(row, dict) for row in raw),
            f"result: sub_games must be a list of row objects, declared {type(raw).__name__}",
        )
    subs = [row for row in raw if isinstance(row, dict)] if isinstance(raw, list) else []
    declared_count = result.get("num_sub_games")
    if isinstance(declared_count, int):
        report.check(
            len(subs) == declared_count,
            f"result: {len(subs)} sub-game rows against num_sub_games={declared_count}",
        )
        promised = (declaration or {}).get("num_sub_games")
        if isinstance(promised, int):
            report.check(
                promised == declared_count,
                f"the declaration promised {promised} sub-games, the result reports "
                f"{declared_count} -- the dropped-game shape neither file shows alone",
            )
    well_formed = _check_rows(subs, report)
    final = result.get("final_result") or {}
    totals = check_totals(subs, final, report, tie_score)
    check_league_fields(final, subs, totals, report, well_formed=well_formed)
    if "mutual_agreement" in result:
        report.check(
            isinstance(result["mutual_agreement"], dict),
            f"result: mutual_agreement must be an object, got "
            f"{result['mutual_agreement']!r}",
        )
    listed = {
        row["sub_game_number"]
        for row in subs
        if isinstance(row.get("sub_game_number"), int) and not isinstance(
            row["sub_game_number"], bool
        )
    }
    if listed and logged:
        report.check(
            logged <= listed,
            f"every log file's sub-game must appear in the result: logs present for "
            f"{sorted(logged)}, result lists {sorted(listed)}",
        )
