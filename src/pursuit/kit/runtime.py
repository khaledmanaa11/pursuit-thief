"""Kit mode's process entry point: bind the seat, dial the opponent, play the series.

`pursuit.main` hands one role process to :func:`run` when `kit.json` (or `PURSUIT_PROTOCOL`)
selects `reference-v3`. What it builds is the mirror image of the v1.00 path -- one server, one
client, one series -- and the three things it does differently are all forced by the kit's wire:

* **This process is simultaneously a server and a client.** MCP pushes one way per session, so
  a peer that only serves answers tools and plays nothing; the four kit tools listen on this
  seat's own `internal_port`, and every outbound call goes straight to `PURSUIT_OPPONENT_URL`.
  There is no default for that URL: dialling a guessed address is how a series is played
  against nobody.
* **The seat binds a PRIVATE port, not the public one.** The opponent sees the gateway
  (`scripts/kit_gateway.py`), which forwards inbound calls to whichever seat owns the current
  sub-game. Loopback self-play skips the gateway entirely and points the two seats at each
  other, which is why the URL is an environment variable rather than a config leaf.
* **The server task is cancelled when the series ends.** A settled peer that keeps listening
  swallows the next greeting into a queue nobody drains, and the opponent burns its whole
  connect budget on a message we acknowledged (kit WARNINGS section 5).

THE EXIT CODE IS THE SETTLEMENT, NOT THE SCOREBOARD. Zero means every sub-game this seat owned
settled under the one settlement rule; losing all six settles perfectly well. Non-zero means a
played sub-game could not be settled, which is the state where no result artifact may be
written at all.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
from pathlib import Path

from pursuit.kit.client import KitPeerClient
from pursuit.kit.config import load_kit_config
from pursuit.kit.runtime_env import (
    ENV_OPPONENT_GROUP,
    ENV_OPPONENT_URL,
    KIT_PROTOCOL,
    artifact_root,
    declared_games,
    kit_selected,
    our_group_id,
    self_play,
    sub_games,
)
from pursuit.kit.runtime_wiring import greeting_identity, llm_model_name, turn_factories
from pursuit.kit.series import SeriesReport, SeriesRunner
from pursuit.kit.series_wire import LoopClock
from pursuit.kit.tools import Inboxes, build_kit_server, register_kit_tools
from pursuit.network.agent_wiring import load_agent_config

__all__ = ["EXIT_UNSETTLED", "KIT_PROTOCOL", "exit_code", "hush_shutdown_noise",
           "kit_selected", "run", "run_series"]

#: A played sub-game that could not be settled -- structural, a conventional non-zero status.
EXIT_UNSETTLED = 1

HTTP_TRANSPORT = "http"
#: The logger uvicorn reports its own cancelled lifespan task on.
UVICORN_LOGGER = "uvicorn.error"
NO_OPPONENT_URL = (
    f"{ENV_OPPONENT_URL} is not set. Kit mode dials the opponent directly and there is no "
    f"default: export the opponent's public MCP URL (or, for loopback self-play, the other "
    f"seat's internal one -- scripts/kit_launch.py does it for you)."
)
BANNER = "=== PURSUIT KIT SEAT {role} ({group}) on http://{host}:{port}/mcp ==="
OPPONENT_LINE = "=== opponent {url} (group {group}) | artifacts -> {root} ==="
SELF_PLAY_LINE = "=== SELF-PLAY REHEARSAL: both seats pinned, sub-games not alternating ==="


def opponent_url() -> str:
    """The opponent's MCP URL. Raises ValueError naming the variable when unset."""
    url = os.environ.get(ENV_OPPONENT_URL)
    if not url:
        raise ValueError(NO_OPPONENT_URL)
    return url


def build_runner(config_dir: Path | str, agent_cfg, cfg, inboxes: Inboxes,
                 client) -> SeriesRunner:
    """Assemble the series runner for THIS role process from its already-loaded config."""
    directory = Path(config_dir)
    group_id = our_group_id(cfg)
    llm_model = llm_model_name(agent_cfg)
    brain_factory, hint_factory = turn_factories(agent_cfg, cfg)
    return SeriesRunner(
        cfg=cfg, agent_cfg=agent_cfg, our_group=group_id, group_name=cfg.group_name,
        opponent_group=os.environ.get(ENV_OPPONENT_GROUP) or None, role_process=agent_cfg.role,
        inboxes=inboxes, client=client, brain_factory=brain_factory, hint_factory=hint_factory,
        clock=LoopClock(), artifact_root=artifact_root(directory, cfg),
        identity=greeting_identity(directory, cfg, group_id=group_id, llm_model=llm_model),
        llm_model=llm_model, num_games_declared=declared_games(cfg), num_games=sub_games(),
        fixed_seat=self_play())


def hush_shutdown_noise() -> None:
    """Mute uvicorn's error logger for the rest of this process.

    Cancelling the listener is how a settled peer stops accepting, and uvicorn reports the
    cancellation of its own lifespan task as an ERROR traceback -- not synchronously, but while
    the event loop tears its remaining tasks down after we have already returned. Printed after
    a clean series it reads like a crash, and the console IS the retained evidence for a league
    round. Nothing restores the level because by then nothing else runs; a caller that needs
    the logger back (a test) saves and restores it itself.
    """
    logging.getLogger(UVICORN_LOGGER).setLevel(logging.CRITICAL)


async def run_series(runner: SeriesRunner, mcp, *, host: str, port: int) -> SeriesReport:
    """Serve the four kit tools and play the series on ONE event loop, then stop listening."""
    server = asyncio.create_task(mcp.run_async(transport=HTTP_TRANSPORT, host=host, port=port))
    try:
        await runner.clock.rest(runner.budgets.poll_interval)
        return await runner.run()
    finally:
        hush_shutdown_noise()
        server.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await server


def exit_code(report: SeriesReport) -> int:
    """0 only when every sub-game this seat's schedule gave it settled and left a summary.

    THE EXIT CODE IS THE SETTLEMENT, NOT THE SCOREBOARD: losing every sub-game settles
    perfectly well, while one unsettled row is the state in which no result artifact may be
    written at all -- so it has to reach whatever started this process.
    """
    if not report.settled or report.expected < 1:
        return EXIT_UNSETTLED
    return 0 if len(report.summaries) == report.expected else EXIT_UNSETTLED


async def run(config_dir: Path | str) -> int:
    """Play this seat's whole kit series. 0 when every sub-game it owned settled."""
    agent_cfg = load_agent_config(config_dir)
    cfg = load_kit_config(config_dir)
    inboxes = Inboxes()
    client = KitPeerClient.from_network_params(opponent_url(), agent_cfg.net)
    runner = build_runner(config_dir, agent_cfg, cfg, inboxes, client)
    mcp = build_kit_server(f"{runner.role_process.value}-{runner.our_group}")
    register_kit_tools(mcp, inboxes)
    host, port = agent_cfg.net.host, cfg.port_for(runner.role_process.value)
    print(BANNER.format(role=runner.role_process.value, group=runner.our_group,
                        host=host, port=port))
    print(OPPONENT_LINE.format(url=client.url, group=runner.opponent_group,
                               root=runner.artifact_root))
    if runner.fixed_seat:
        print(SELF_PLAY_LINE)
    try:
        report = await run_series(runner, mcp, host=host, port=port)
    finally:
        await client.close()
    print(f"=== SERIES {report.game_id or '(no match)'}: "
          f"{len(report.summaries)} sub-game(s), settled={report.settled} {report.note}")
    return exit_code(report)
