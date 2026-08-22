"""`final_result`'s graded half: winner, wins, ties, tokens, counts, diversity.

Every gate here is CONDITIONAL ON ITS OWN KEY BEING PRESENT and posture-aware.
A friendly (uncounted) series legitimately declares unbumped counts and an
all-false `diversity_reward_applied` beside a real winner, so absence of an
award never fails -- only arithmetic impossibilities and awards to the wrong
side do. Arming those fields in a series that does not count is the false
declaration App. E rules 37-38 punish, and no checker can tell the postures
apart from the outside; what it CAN refuse is a reward to a loser.

THE GATES JUDGE AGAINST `basis`: the declared totals when they are healthy,
else the totals derived from the rows. The kit nested every league gate under
a healthy `total_score` once, and a result that simply omitted that one key
escaped all of them at once -- `winner_group` naming the loser included.
"""

from __future__ import annotations

from pursuit.kit.bundle_report import Report, numeric_map

__all__ = ["check_league_fields"]

#: A row scored `{0}` on every side: a sanction (timeout, technical loss,
#: tamper forfeit) credited to nobody, and the reason the naive
#: won + won + ties == num_sub_games identity fails any series carrying one.
ZEROED_SCORES = frozenset({0})


def _check_winner(final: dict, basis: dict, report: Report) -> None:
    winner = final["winner_group"]
    if len(set(basis.values())) == 1:
        report.check(
            winner is None and bool(final.get("series_tie")),
            f"result: totals {basis} are equal, so there is NO winner and the series tie "
            f"must be declared; got winner_group={winner!r}, "
            f"series_tie={final.get('series_tie')!r}",
        )
        return
    true_winner = max(basis, key=lambda group: basis[group])
    report.check(
        winner == true_winner,
        f"result: totals {basis} but winner_group={winner!r}",
    )


def _check_won_and_ties(final: dict, subs: list[dict], groups: set, report: Report) -> None:
    scored = [row for row in subs if numeric_map(row.get("score"))]
    if "sub_games_won" in final and scored:
        derived = {
            group: sum(
                1
                for row in scored
                if all(g in row["score"] for g in groups)
                and row["score"][group] == max(row["score"].values())
                and len(set(row["score"].values())) > 1
            )
            for group in groups
        }
        declared = final["sub_games_won"]
        report.check(
            isinstance(declared, dict)
            and {group: declared.get(group) for group in groups} == derived,
            f"result: sub_games_won must derive from the rows -- rows give {derived}, "
            f"declared {declared!r}",
        )
    if "ties" not in final or len(scored) != len(subs) or not subs:
        return
    zeroed = sum(1 for row in subs if set(row["score"].values()) == ZEROED_SCORES)
    tie_rows = sum(
        1
        for row in subs
        if len(set(row["score"].values())) == 1
        and set(row["score"].values()) != ZEROED_SCORES
    )
    won = sum(1 for row in subs if len(set(row["score"].values())) > 1)
    report.check(
        won + tie_rows + zeroed == len(subs) and final["ties"] == tie_rows,
        f"result: won + tie rows + zeroed rows must equal the sub-game count, and ties must "
        f"count the tied rows -- rows give won {won}, ties {tie_rows}, zeroed {zeroed} of "
        f"{len(subs)}; declared ties {final['ties']!r}",
    )


def _check_tokens(final: dict, subs: list[dict], groups: set, report: Report) -> None:
    if "tokens_total_series" not in final or not subs or not all("tokens" in r for r in subs):
        return
    declared = final["tokens_total_series"]
    if not report.check(
        all(numeric_map(row.get("tokens")) for row in subs) and isinstance(declared, dict),
        f"result: per-row tokens and tokens_total_series must be numeric maps -- rows "
        f"{[row.get('tokens') for row in subs]!r}, declared {declared!r}",
    ):
        return
    derived = {group: sum(row["tokens"].get(group, 0) for row in subs) for group in groups}
    report.check(
        {group: declared.get(group) for group in groups} == derived,
        f"result: tokens_total_series must be the sum of the per-row tokens -- rows sum to "
        f"{derived}, declared {declared}",
    )


def _check_counts(final: dict, report: Report) -> None:
    counts = final["games_played_including_this"]
    report.check(
        isinstance(counts, dict)
        and all(
            value is None
            or (isinstance(value, int) and not isinstance(value, bool) and value >= 0)
            for value in counts.values()
        ),
        f"result: games_played_including_this must be a per-group map of non-negative "
        f"integers, or null where a side is unclaimed; declared {counts!r}",
    )


def _check_diversity(final: dict, report: Report) -> None:
    applied = final["diversity_reward_applied"]
    awarded = [g for g, v in applied.items() if v] if isinstance(applied, dict) else []
    report.check(
        isinstance(applied, dict)
        and all(group == final.get("winner_group") for group in awarded)
        and (not awarded or bool(final.get("first_meeting_between_groups"))),
        f"result: a diversity reward goes only to the WINNER of a FIRST meeting (all-false "
        f"is always legal) -- awarded to {awarded}, winner "
        f"{final.get('winner_group')!r}, first meeting "
        f"{final.get('first_meeting_between_groups')!r}",
    )


def check_league_fields(
    final: dict, subs: list[dict], totals: dict, report: Report, *, well_formed: bool
) -> None:
    """Run every league gate whose key the result declares."""
    declared = final.get("total_score")
    basis = declared if numeric_map(declared) else (totals or {})
    if basis:
        if "winner_group" in final:
            _check_winner(final, basis, report)
        if well_formed:
            _check_won_and_ties(final, subs, set(basis), report)
            _check_tokens(final, subs, set(basis), report)
    if "games_played_including_this" in final:
        _check_counts(final, report)
    if "diversity_reward_applied" in final:
        _check_diversity(final, report)
