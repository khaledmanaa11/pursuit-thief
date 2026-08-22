"""Standalone per-agent league entry point (NET-01, NET-04, D-02).

    uv run python -m pursuit.main --config-dir <this agent's config directory>
    uv run python -m pursuit.main --config-dir <this agent's config directory> --check-config

This process is one complete, independent agent. The other side is a
separate process started the SAME way, pointed at the OTHER role's own
config directory via a different --config-dir. The two share no runtime
state (NET-02) and there is no referee (D-01) -- scripts/dev_launch.py only
spawns two copies of this exact command, one per role's directory.

A thin shell: it parses --config-dir, loads the resolved config, and hands
off to `agent_lifecycle.run_agent`. It holds no game rule, no turn logic and
no state machine of its own.

ONE FORK, AND THE CONFIG DIRECTORY DECIDES IT. `config/<role>/kit.json`'s
`protocol` selects which wire THIS seat speaks: `pursuit-v1` is the protocol
built in phases 2-8 and is what ships, `reference-v3` is the league kit's
(Phase 9) and hands off to `pursuit.kit.runtime.run` instead. The environment
variable `PURSUIT_PROTOCOL` overrides the file so a rehearsal never has to
edit the shipped config -- see `pursuit.kit.runtime_env` for why that matters.
A directory with no kit.json at all is not in kit mode, which keeps every
pre-Phase-9 config and test on the path it was written for.
"""

from __future__ import annotations

import argparse
import asyncio

from pursuit.constants import Outcome
from pursuit.kit.runtime import kit_selected
from pursuit.kit.runtime import run as run_kit_series
from pursuit.network import agent_lifecycle

# A technical loss -- including one the Final-Reveal mutual audit declared
# after catching a forged or withheld reveal -- must be visible to whatever
# started this process, not just buried in the JSONL (06-05, Gap 2).
# Structural: a conventional non-zero exit status, not a PARAMETERS.md value.
EXIT_TECHNICAL_LOSS = 1


def build_parser() -> argparse.ArgumentParser:
    """--config-dir names the per-agent directory (NET-01): role and both
    endpoints come from there, and it is the only way the two agents'
    commands differ."""
    parser = argparse.ArgumentParser(description="Run one pursuit agent, standalone.")
    parser.add_argument(
        "--config-dir", required=True,
        help="Per-agent config directory, e.g. this agent's own role directory under config/",
    )
    parser.add_argument(
        "--check-config", action="store_true",
        help="Load and print the resolved role/endpoints, then exit without starting a server.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    cfg = agent_lifecycle.load_agent_config(args.config_dir)

    if args.check_config:
        print(f"role={cfg.role}")
        print(f"listen={cfg.net.host}:{cfg.net.port}")
        print(f"opponent_url={cfg.net.opponent_url}")
        return 0

    if kit_selected(args.config_dir):
        return asyncio.run(run_kit_series(args.config_dir))

    outcome = asyncio.run(agent_lifecycle.run_agent(args.config_dir))
    return EXIT_TECHNICAL_LOSS if outcome is Outcome.TECHNICAL_LOSS else 0


if __name__ == "__main__":
    raise SystemExit(main())
