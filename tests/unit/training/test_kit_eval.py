"""training/kit_eval.py: the kit-rules measurement and its report.

What this file proves. The two factory tables expose exactly the seats the report names
and build policies with a `decide`; `run_matchup` counts survivals and rounds honestly
(zero games is zero rounds and no capture round, never a division); `Matchup.line` carries
the names, the rate and its interval; and `main` runs end to end on the signed config --
read only -- writing one JSON row per pair, and refuses an unknown seat name loudly.
"""

from __future__ import annotations

import json

import pytest

from tests.unit.training.kit_fixtures import RULES, START, trail_factory
from training import kit_eval
from training.kit_eval import Matchup, cop_factories, run_matchup, thief_factories

BUDGET_MS = 5.0
THIEVES = {"greedy_evade", "greedy_evader", "value_search", "kit_evader"}
COPS = {"greedy_chase", "random_walk", "chaser_cop", "kit_chaser"}


def _row(survivals: int, games: int, capture=None) -> Matchup:
    return Matchup(thief="t", cop="c", games=games, survivals=survivals, budget_ms=BUDGET_MS,
                   mean_rounds=30.0, mean_capture_round=capture)


def test_the_factory_tables_name_every_measured_seat(default_params) -> None:
    assert set(thief_factories(default_params, BUDGET_MS)) == THIEVES
    assert set(cop_factories(default_params, BUDGET_MS)) == COPS


def test_every_factory_builds_a_policy(default_params) -> None:
    for factory in thief_factories(default_params, BUDGET_MS).values():
        assert callable(factory(1).decide)
    for factory in cop_factories(default_params, BUDGET_MS).values():
        assert callable(factory(1).decide)


def test_matchup_rate_and_line() -> None:
    row = _row(3, 4, capture=12.0)
    assert row.rate == 0.75
    line = row.line()
    assert "t" in line and "c" in line and "survival" in line and "75.0%" in line
    assert "12.0" in line


def test_matchup_with_no_games_reports_a_zero_rate_and_no_capture() -> None:
    row = _row(0, 0)
    assert row.rate == 0.0 and "n/a" in row.line()


def test_run_matchup_plays_the_requested_number_of_seeded_games(default_params) -> None:
    thieves, cops = thief_factories(default_params, BUDGET_MS), cop_factories(default_params, BUDGET_MS)
    row = run_matchup("greedy_evade", "random_walk", thief_factory=thieves["greedy_evade"],
                      cop_factory=cops["random_walk"], games=2, rules=RULES, start=START,
                      trail_factory=trail_factory, budget_ms=BUDGET_MS)
    assert (row.games, row.thief, row.cop, row.budget_ms) == (2, "greedy_evade", "random_walk", 5.0)
    assert 0 <= row.survivals <= 2 and 0 < row.mean_rounds <= RULES.survival_threshold


def test_run_matchup_with_zero_games_divides_nothing(default_params) -> None:
    thieves, cops = thief_factories(default_params, BUDGET_MS), cop_factories(default_params, BUDGET_MS)
    row = run_matchup("greedy_evade", "random_walk", thief_factory=thieves["greedy_evade"],
                      cop_factory=cops["random_walk"], games=0, rules=RULES, start=START,
                      trail_factory=trail_factory, budget_ms=BUDGET_MS)
    assert (row.games, row.survivals, row.mean_rounds, row.mean_capture_round) == (0, 0, 0.0, None)


def test_main_runs_one_pair_end_to_end_and_writes_its_row(tmp_path, capsys) -> None:
    """Reads config/police/kit.json and config/thief/strategy.json -- never writes them."""
    out = tmp_path / "rows.json"
    code = kit_eval.main(["--games", "1", "--budget-ms", str(BUDGET_MS), "--thief", "greedy_evade",
                          "--cop", "random_walk", "--json", str(out)])
    assert code == 0
    rows = json.loads(out.read_text(encoding="utf-8"))
    assert len(rows) == 1 and rows[0]["thief"] == "greedy_evade" and rows[0]["games"] == 1
    assert {"survivals", "mean_rounds", "mean_capture_round", "budget_ms"} <= set(rows[0])
    assert "survival" in capsys.readouterr().out


def test_main_refuses_an_unknown_seat_name() -> None:
    with pytest.raises(KeyError, match="no_such_thief"):
        kit_eval.main(["--games", "1", "--thief", "no_such_thief", "--cop", "random_walk"])


def test_parse_defaults_are_the_documented_ones() -> None:
    args = kit_eval._parse([])  # noqa: SLF001 (the CLI surface is the contract)
    assert (args.games, args.budget_ms, args.json) == (
        kit_eval.DEFAULT_GAMES, kit_eval.DEFAULT_BUDGET_MS, None)
    assert args.thief is None and args.cop is None
