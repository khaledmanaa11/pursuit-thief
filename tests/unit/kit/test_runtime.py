"""`kit/runtime.py` -- the seat's entry point, assembled offline.

Nothing here binds a port or opens a socket: `run()` is the one function that does, and it is
left to the live path (`scripts/kit_launch.py`, which is what proves it end to end). What IS
asserted offline is the wiring a league day depends on and cannot re-check -- which port a
seat would bind, which URL it would dial, what identity it would sign with -- plus the two
refusals a human meets first and the exit code the launcher reads.

The shipped `config/police` directory is read, never written.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

import pytest

from pursuit.kit.config import load_kit_config
from pursuit.kit.runtime import (
    EXIT_UNSETTLED,
    UVICORN_LOGGER,
    build_runner,
    exit_code,
    hush_shutdown_noise,
    opponent_url,
    run_series,
)
from pursuit.kit.runtime_env import (
    ENV_ARTIFACT_DIR,
    ENV_DECLARED,
    ENV_OPPONENT_GROUP,
    ENV_OPPONENT_URL,
    ENV_SELF_PLAY,
    SELF_PLAY_ON,
)
from pursuit.kit.series import SeriesReport
from pursuit.kit.tools import Inboxes
from pursuit.network.agent_wiring import load_agent_config
from tests.unit.kit.series_fakes import LoopClient, TickClock

CONFIG_DIR = Path(__file__).resolve().parents[3] / "config" / "police"
OPPONENT = "zz-opponent"


@pytest.fixture(autouse=True)
def _keep_uvicorn_audible():
    """`hush_shutdown_noise` never restores -- the process it runs in is exiting. A test
    process is not, so every case here puts the level back."""
    logger = logging.getLogger(UVICORN_LOGGER)
    level = logger.level
    yield
    logger.setLevel(level)


@pytest.fixture
def armed(monkeypatch, tmp_path):
    """The environment a self-play seat is started with, pointed at a throwaway root."""
    monkeypatch.setenv(ENV_SELF_PLAY, SELF_PLAY_ON)
    monkeypatch.setenv(ENV_DECLARED, "0")
    monkeypatch.setenv(ENV_OPPONENT_URL, "http://127.0.0.1:8012/mcp")
    monkeypatch.setenv(ENV_OPPONENT_GROUP, OPPONENT)
    monkeypatch.setenv(ENV_ARTIFACT_DIR, str(tmp_path))
    return tmp_path


def a_runner(tmp_path):
    return build_runner(CONFIG_DIR, load_agent_config(CONFIG_DIR), load_kit_config(CONFIG_DIR),
                        Inboxes(), LoopClient())


def test_the_opponent_url_has_no_default(monkeypatch):
    """The error case: dialling a guessed address is how a series is played against nobody."""
    monkeypatch.delenv(ENV_OPPONENT_URL, raising=False)
    with pytest.raises(ValueError, match=ENV_OPPONENT_URL):
        opponent_url()
    monkeypatch.setenv(ENV_OPPONENT_URL, "http://peer/mcp")
    assert opponent_url() == "http://peer/mcp"


def test_a_built_runner_signs_with_our_team_code_and_knows_its_schedule(armed):
    runner = a_runner(armed)
    cfg = load_kit_config(CONFIG_DIR)
    assert runner.our_group == cfg.group_id and runner.opponent_group == OPPONENT
    assert runner.num_games_declared == 0 and runner.artifact_root == armed
    assert runner.schedule() == tuple(range(1, cfg.terms.num_games + 1)), "self-play pins seats"


def test_a_built_runner_carries_the_rule_49_repository_links(armed):
    identity = a_runner(armed).identity
    assert set(identity["repos"]) == {"cop", "thief"}
    assert identity["group_id"] == load_kit_config(CONFIG_DIR).group_id
    assert identity["llm_model"], "the declared model is never blank (rule 38)"


def test_a_built_runner_binds_the_private_seat_port_not_the_public_one(armed):
    cfg = load_kit_config(CONFIG_DIR)
    assert cfg.port_for("police") == cfg.internal_port["police"]
    assert cfg.port_for("police") != cfg.gateway.public_port


def test_the_factories_hand_out_a_fresh_brain_per_sub_game(armed):
    runner = a_runner(armed)
    first = runner.brain_factory(runner.role_process, 1)
    second = runner.brain_factory(runner.role_process, 2)
    assert first is not second, "a belief map carried over is a posterior about another board"
    assert runner.hint_factory(first, 1).hint_max_words == runner.cfg.terms.hint_max_words


def test_the_exit_code_is_the_settlement_not_the_scoreboard():
    settled = SeriesReport(summaries=[{"n": 1}], settled=True, expected=1)
    assert exit_code(settled) == 0
    assert exit_code(SeriesReport(summaries=[{"n": 1}], settled=False, expected=1)) == 1
    short = SeriesReport(summaries=[{"n": 1}], settled=True, expected=2)
    assert exit_code(short) == EXIT_UNSETTLED, "a dropped sub-game is never a clean exit"
    assert exit_code(SeriesReport()) == EXIT_UNSETTLED, "no schedule played is not success"


def test_hushing_the_shutdown_mutes_uvicorns_error_logger():
    hush_shutdown_noise()
    assert logging.getLogger(UVICORN_LOGGER).level == logging.CRITICAL


async def test_run_series_stops_listening_once_the_series_is_over():
    """A settled peer that keeps listening swallows the next greeting into a dead queue."""
    started = asyncio.Event()

    class ForeverServer:
        async def run_async(self, **kwargs) -> None:
            started.set()
            await asyncio.sleep(3600)

    class DoneRunner:
        clock = TickClock()
        budgets = type("B", (), {"poll_interval": 0.01})()

        async def run(self) -> SeriesReport:
            await started.wait()
            return SeriesReport(game_id="a-vs-b", settled=True, expected=0)

    report = await run_series(DoneRunner(), ForeverServer(), host="127.0.0.1", port=1)
    assert report.game_id == "a-vs-b"


async def test_run_series_stops_listening_even_when_the_series_raises():
    """The error case: a crashing series must not leave a listening socket behind."""

    class Server:
        def __init__(self) -> None:
            self.cancelled = False

        async def run_async(self, **kwargs) -> None:
            try:
                await asyncio.sleep(3600)
            except asyncio.CancelledError:
                self.cancelled = True
                raise

    class Angry:
        clock = TickClock()
        budgets = type("B", (), {"poll_interval": 0.01})()

        async def run(self) -> SeriesReport:
            raise RuntimeError("the series blew up")

    server = Server()
    with pytest.raises(RuntimeError, match="blew up"):
        await run_series(Angry(), server, host="127.0.0.1", port=1)
    assert server.cancelled
