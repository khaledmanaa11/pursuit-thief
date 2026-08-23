"""Report one finished league series: assemble, check, send, record.

The kit-mode counterpart of `live_send.py`, and it inherits that script's one
hard lesson: `--recipient` IS REQUIRED AND HAS NO DEFAULT. `reporting.json`
carries the lecturer's grading address and nothing else, so a tool that "just
used the config" mailed a throwaway self-play report to the person grading the
project. To reach the mandatory destination you type `--recipient mandatory`;
to rehearse you type your own address.

`--scored/--unscored` is required for the same reason from the other side.
Whether a series counts is a claim under App. E rules 37-38 and rule 52's
one-counted-series-per-opponent bound, and defaulting it either way would let
the bound be dodged by omission. The ledger row is written only after Gmail
has accepted the message, so a failed send leaves nothing to unpick.

Nothing here decides anything about the game: the rows come from the sub-game
summaries the series wrote as it played, the aggregate is derived from the
rows, and the bundle is checked by our port of the opponent's own checker
before a byte leaves the machine.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from live_send import (
    LECTURER_BANNER,
    MANDATORY_TOKEN,
    NOT_SENT_LINE,
    REHEARSAL_BANNER,
    SENT_LINE,
    resolve_recipient,
)
from live_send_core import live_params

from pursuit.kit.canonical import game_id as derive_game_id
from pursuit.kit.config import load_kit_config
from pursuit.kit.outcome import scores_from, tie_score
from pursuit.kit.report import (
    load_series,
    played_terms,
    send_result,
    series_commit,
    write_series_artifacts,
)
from pursuit.services.reporting.league_ledger import record_league_game
from pursuit.shared.config import load_game_params

LEDGER_LINE = "=== LEAGUE LEDGER: recorded {word} vs {opponent} (scored={scored}) ==="
NO_CONFIRM = (
    "refusing: pass --confirm-live-send. This sends REAL mail and cannot be undone "
    "(App. E rule 35)."
)


def _parse(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--series-dir", required=True,
                        help="game_artifacts/kit/<game_id>: the sub-game summaries and the "
                             "config/log artifacts of one series")
    parser.add_argument("--config-dir", required=True, help="config/police or config/thief")
    parser.add_argument("--recipient", required=True,
                        help=f"your own address to rehearse, or the literal "
                             f"'{MANDATORY_TOKEN}' to mail the lecturer's grading address. "
                             f"No default, deliberately.")
    parser.add_argument("--confirm-live-send", action="store_true",
                        help="required: this transmits a real message and cannot be undone")
    parser.add_argument("--opponent-code", default=None,
                        help="the opponent's group id, cross-checked against the summaries")
    counted = parser.add_mutually_exclusive_group(required=True)
    counted.add_argument("--scored", dest="scored", action="store_true",
                         help="this series counts for the league (rule 52)")
    counted.add_argument("--unscored", dest="scored", action="store_false",
                         help="a friendly: recorded, never counted")
    parser.set_defaults(scored=None)
    return parser.parse_args(argv)


def _opponent(summaries: list[dict], declared: str | None) -> str:
    """The opponent's group id, from the summaries and any `--opponent-code`."""
    named = {summary["opponent_group"] for summary in summaries}
    if len(named) != 1:
        raise ValueError(f"the sub-game summaries name several opponents: {sorted(named)}")
    opponent = next(iter(named))
    if declared is not None and declared != opponent:
        raise ValueError(
            f"--opponent-code {declared!r} disagrees with the summaries' {opponent!r}"
        )
    return opponent


def _group_blocks(cfg, pair: tuple, ours: str, commit: str) -> list[dict]:
    """The declaration's two group blocks, in the sorted (group_1, group_2) order.

    The opponent's block carries only the id we actually know. Their members,
    repos and hardware are theirs to declare in their own bundle, and inventing
    them here would put a fabricated identity under our signature.
    """
    blocks = []
    for group in pair:
        block = {"group_id": group}
        if group == ours:
            block.update({
                "group_name": cfg.group_name,
                "members": list(cfg.members),
                "code_version": cfg.version,
                "github_commit": commit,
            })
        blocks.append(block)
    return blocks


def _record(result_path: Path, args, *, ours: str, opponent: str, commit: str) -> None:
    """Append the series to the per-opponent league ledger, after a clean send."""
    final = json.loads(result_path.read_text(encoding="utf-8"))["final_result"]
    word = "tie" if final["series_tie"] else (
        "win" if final["winner_group"] == ours else "loss"
    )
    record_league_game(
        args.config_dir,
        opponent=opponent,
        game_id=derive_game_id(ours, opponent),
        scored=args.scored,
        outcome=word,
        commit_hash=commit,
    )
    print(LEDGER_LINE.format(word=word, opponent=opponent, scored=args.scored))


def main(argv: list[str] | None = None, *, transport_builder=None) -> int:
    args = _parse(sys.argv[1:] if argv is None else argv)
    if not args.confirm_live_send:
        print(NO_CONFIRM, file=sys.stderr)
        return 2
    cfg = load_kit_config(args.config_dir)
    params = load_game_params(Path(args.config_dir) / "game_params.json")
    summaries = load_series(args.series_dir, cfg.terms.num_games)
    ours, opponent = cfg.group_id, _opponent(summaries, args.opponent_code)
    commit = series_commit(summaries)
    pair = tuple(sorted([ours, opponent]))
    written = write_series_artifacts(
        args.series_dir, summaries,
        groups=pair, group_blocks=_group_blocks(cfg, pair, ours, commit),
        scores=scores_from(params), tie_score=tie_score(params),
        terms=played_terms(args.series_dir, derive_game_id(*pair)), confirmed=False,
    )
    result_path = written[-1]
    try:
        recipient, mandatory = resolve_recipient(
            args.recipient, live_params(args.config_dir).recipient
        )
    except ValueError as exc:
        print(f"refusing: {exc}", file=sys.stderr)
        return 2
    print((LECTURER_BANNER if mandatory else REHEARSAL_BANNER).format(recipient=recipient))
    outcome, receipt = asyncio.run(send_result(
        result_path, args.config_dir, recipient=recipient, confirm=True,
        transport_builder=transport_builder,
    ))
    if not outcome.sent:
        print(NOT_SENT_LINE.format(refusal=outcome.refusal), file=sys.stderr)
        return 1
    print(SENT_LINE.format(message_id=receipt.message_id))
    print(f"recipient={recipient}  report={result_path.name}")
    _record(result_path, args, ours=ours, opponent=opponent, commit=commit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
