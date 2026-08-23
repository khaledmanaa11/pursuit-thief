"""Measure our seats under the league kit's rules against every baseline, with intervals.

    uv run python -m training.kit_eval --games 500 --budget-ms 30 --json artifacts/kit_eval.json
    uv run python -m training.kit_eval --thief kit_evader --cop chaser_cop   # one matchup

For every (thief, cop) pair this reports the thief's survival rate with its 95% Wilson
interval (`training/arena.wilson`, the same interval the v1.00 arena reports), the mean
number of thief moves the game lasted, and the mean round of the captures that happened.
Games are seeded from a fixed list, `EVAL_SEED + index`, so a rerun reproduces exactly.

THE BUDGET IS THE ARENA'S, NOT THE LEAGUE'S. Five hundred games of a search that thinks for
two seconds a move would take a day per pair, so the arena gives the search brains a smaller
allowance and reports which one it used; the league allowance is `strategy.json`'s
`max_decision_ms`, and `--budget-ms` at that value measures league play at league cost.

The opening, the ceilings and the scent terms are read from `config/police/kit.json` and
`game_params.json` -- the signed terms -- never typed here.
"""

from __future__ import annotations

import argparse
import json
import random
from dataclasses import asdict, dataclass
from pathlib import Path

from pursuit.kit.config import load_kit_config
from pursuit.shared.config import load_game_params
from pursuit.shared.strategy_config import load_strategy_config
from pursuit.strategy.kitbrains import KitChaser, KitEvader
from pursuit.strategy.kitgame import COP, THIEF, KitRules, opening
from pursuit.strategy.naive import ChaserCop, GreedyEvader
from pursuit.strategy.valuebrain import ValueSearchBrain
from training.arena import wilson
from training.kit_arena import play_kit_game, trail_factory_from
from training.kit_policies import BrainPolicy, GreedyChase, GreedyEvade, RandomWalk

DEFAULT_CONFIG = Path("config/police")
THIEF_CONFIG = Path("config/thief")
GAME_PARAMS_FILE = "game_params.json"
STRATEGY_FILE = "strategy.json"
#: The v1.00 arena's base seed (`training/run_eval.py`), reused so the two report one list.
EVAL_SEED = 90210
DEFAULT_GAMES = 500
DEFAULT_BUDGET_MS = 30.0


@dataclass(frozen=True)
class Matchup:
    """One (thief, cop) pair measured over `games` seeded games."""

    thief: str
    cop: str
    games: int
    survivals: int
    budget_ms: float
    mean_rounds: float
    mean_capture_round: float | None

    @property
    def rate(self) -> float:
        return self.survivals / self.games if self.games else 0.0

    def line(self) -> str:
        low, high = wilson(self.survivals, self.games)
        captured = ("n/a" if self.mean_capture_round is None
                    else f"{self.mean_capture_round:5.1f}")
        return (f"{self.thief:<14} vs {self.cop:<14} survival {self.survivals:4d}/{self.games:<4d}"
                f" {self.rate:6.1%} [{low:5.1%}, {high:5.1%}]  rounds {self.mean_rounds:5.1f}"
                f"  capture@ {captured}")


def thief_factories(params, budget_ms: float, strategy=None) -> dict:
    """Name -> `factory(seed) -> Policy` for every thief the arena measures.

    `strategy` is the thief's loaded `StrategyParams`, so `value_search` plays the shipped
    `weights.json` and leaf mode rather than the hand-set prior.
    """
    return {
        "greedy_evade": lambda seed: GreedyEvade(),
        "greedy_evader": lambda seed: BrainPolicy(
            GreedyEvader(THIEF, game_params=params, rng=random.Random(seed)), THIEF, params,
            "greedy_evader"),
        "value_search": lambda seed: BrainPolicy(
            ValueSearchBrain(THIEF, strategy, game_params=params, rng=random.Random(seed)),
            THIEF, params, "value_search"),
        "kit_evader": lambda seed: BrainPolicy(
            KitEvader(THIEF, game_params=params, rng=random.Random(seed), budget_ms=budget_ms),
            THIEF, params, "kit_evader"),
    }


def cop_factories(params, budget_ms: float) -> dict:
    """Name -> `factory(seed) -> Policy` for every cop the arena measures."""
    return {
        "greedy_chase": lambda seed: GreedyChase(),
        "random_walk": lambda seed: RandomWalk(),
        "chaser_cop": lambda seed: BrainPolicy(
            ChaserCop(COP, game_params=params, use_barriers=True, rng=random.Random(seed)),
            COP, params, "chaser_cop"),
        "kit_chaser": lambda seed: BrainPolicy(
            KitChaser(COP, game_params=params, rng=random.Random(seed), budget_ms=budget_ms),
            COP, params, "kit_chaser"),
    }


def run_matchup(thief_name: str, cop_name: str, *, thief_factory, cop_factory, games: int,
                rules: KitRules, start, trail_factory, budget_ms: float,
                seed: int = EVAL_SEED) -> Matchup:
    """Play `games` seeded games of one pair and summarise them."""
    survivals, rounds, captures = 0, [], []
    for index in range(games):
        game_seed = seed + index
        record = play_kit_game(thief_factory(game_seed), cop_factory(game_seed), rules, start,
                               seed=game_seed, trail_factory=trail_factory)
        rounds.append(record.rounds)
        if record.captured:
            captures.append(record.rounds)
        else:
            survivals += 1
    mean_capture = sum(captures) / len(captures) if captures else None
    return Matchup(thief=thief_name, cop=cop_name, games=games, survivals=survivals,
                   budget_ms=budget_ms, mean_rounds=sum(rounds) / max(1, len(rounds)),
                   mean_capture_round=mean_capture)


def main(argv: list | None = None) -> int:
    """Run every selected pair and print one line each; optionally write them as JSON."""
    args = _parse(argv)
    config = Path(args.config)
    params = load_game_params(config / GAME_PARAMS_FILE)
    kit = load_kit_config(config)
    rules = KitRules(board_size=kit.terms.board_size, max_steps=kit.terms.max_steps,
                     survival_threshold=kit.terms.survival_threshold)
    start = opening(rules, thief_start=kit.terms.thief_start, cop_start=kit.terms.cop_start,
                    quota=kit.terms.barriers_max)
    trails = trail_factory_from(kit.terms, kit.scent_model)
    strategy = load_strategy_config(THIEF_CONFIG / STRATEGY_FILE)
    thieves = thief_factories(params, args.budget_ms, strategy)
    cops = cop_factories(params, args.budget_ms)
    rows = []
    for thief_name in args.thief or sorted(thieves):
        for cop_name in args.cop or sorted(cops):
            row = run_matchup(thief_name, cop_name, thief_factory=thieves[thief_name],
                              cop_factory=cops[cop_name], games=args.games, rules=rules,
                              start=start, trail_factory=trails, budget_ms=args.budget_ms)
            print(row.line(), flush=True)
            rows.append(asdict(row))
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps(rows, indent=2), encoding="utf-8")
    return 0


def _parse(argv: list | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--games", type=int, default=DEFAULT_GAMES)
    parser.add_argument("--budget-ms", type=float, default=DEFAULT_BUDGET_MS)
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--thief", action="append", help="restrict to this thief (repeatable)")
    parser.add_argument("--cop", action="append", help="restrict to this cop (repeatable)")
    parser.add_argument("--json", default=None, help="write the rows here as JSON")
    return parser.parse_args(argv)


if __name__ == "__main__":
    raise SystemExit(main())
