"""Totals are DERIVED from the sub-game rows, and the one allowance above them.

Split from `bundle_result_check` at the 150-line gate.

A declared `total_score` that is not the sum of the row scores is the shape
every totals fraud takes, and the sum is the only number both teams can
compute from the same evidence. THE ONE LEGAL EXCESS is the series tie award,
and it is conditioned three ways at once: `series_tie` must be declared, all
totals must actually be equal, and `winner_group` must be null. The kit added
that coherence gate after a `series_tie: true` on a series nobody tied bought
a free award for both sides.

THE ADDEND IS NEVER A LITERAL HERE (CLAUDE.md rule 1). It comes from the
caller's configured tie score, or from the result's own `tie_score_each`, or
-- with neither available, as when reading a peer's bundle -- an equal positive
delta on both sides is accepted. Refusing that last case would tell an honestly
tied pair not to report, which is the sanction this checker exists to prevent.
"""

from __future__ import annotations

from pursuit.kit.bundle_report import Report, numeric_map

__all__ = ["check_totals", "row_totals"]


def row_totals(subs: list[dict]) -> dict[str, float]:
    """The per-group sum of every row's score -- the basis every gate judges on."""
    totals: dict[str, float] = {}
    for row in subs:
        for gid, score in (row.get("score") or {}).items():
            if isinstance(score, (int, float)) and not isinstance(score, bool):
                totals[gid] = totals.get(gid, 0) + score
    return totals


def _award_ok(deltas: dict, declared: dict, final: dict, tie_score: int | None) -> bool:
    """Is the excess over the summed rows exactly one legal tie award per side?"""
    if len(deltas) != len(declared) or len(set(deltas.values())) != 1:
        return False
    delta = next(iter(deltas.values()))
    agreed = tie_score if tie_score is not None else final.get("tie_score_each")
    if isinstance(agreed, int) and not isinstance(agreed, bool):
        return delta == agreed
    return delta > 0


def check_totals(
    subs: list[dict], final: dict, report: Report, tie_score: int | None
) -> dict:
    """Check `total_score` against the rows; return the row-derived totals."""
    totals = row_totals(subs)
    declared = final.get("total_score")
    if "total_score" in final:
        report.check(
            numeric_map(declared),
            f"result: total_score must be a non-empty per-group map of numbers, "
            f"declared {declared!r}",
        )
    if not (totals and numeric_map(declared)):
        return totals
    summed = {group: totals.get(group) for group in declared}
    coherent = (
        bool(final.get("series_tie"))
        and len(set(declared.values())) == 1
        and final.get("winner_group") is None
    )
    deltas = {
        group: declared[group] - summed[group]
        for group in declared
        if isinstance(summed.get(group), (int, float))
    }
    report.check(
        summed == declared or (coherent and _award_ok(deltas, declared, final, tie_score)),
        f"result: totals must be the sum of the sub-game scores (+the tie award each, and "
        f"only under a COHERENT series tie): summed {totals}, declared {declared}, "
        f"series_tie {final.get('series_tie')!r}. A delta that is not the agreed tie award "
        f"is a league reward baked into the totals; rewards land in the standings, never "
        f"in total_score",
    )
    return totals
