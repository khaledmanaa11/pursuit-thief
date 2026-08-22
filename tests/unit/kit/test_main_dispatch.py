"""`pursuit.main` -- the one fork, and the promise that it changes nothing by default.

`main.py` is the league entry point for BOTH wires, so the risk it carries is asymmetric: a
dispatch that fires when it should not plays the wrong protocol on league day, and one that
never fires leaves the kit path unreachable. Both directions are asserted, with the real
process work replaced by doubles -- nothing here starts a server or plays a game.
"""

from __future__ import annotations

from pathlib import Path

import pursuit.main as entry
from pursuit.constants import Outcome
from pursuit.kit.runtime_env import ENV_PROTOCOL, KIT_PROTOCOL

CONFIG_DIR = str(Path(__file__).resolve().parents[3] / "config" / "police")


def pin(monkeypatch, *, kit: bool, exit_code: int = 0, outcome=Outcome.SURVIVAL) -> dict:
    """Replace both destinations with doubles and record which one was reached."""
    seen: dict = {}

    async def fake_kit(config_dir):
        seen["kit"] = str(config_dir)
        return exit_code

    async def fake_agent(config_dir):
        seen["agent"] = str(config_dir)
        return outcome

    monkeypatch.setattr(entry, "kit_selected", lambda config_dir: kit)
    monkeypatch.setattr(entry, "run_kit_series", fake_kit)
    monkeypatch.setattr(entry.agent_lifecycle, "run_agent", fake_agent)
    return seen


def test_kit_mode_hands_the_process_to_the_kit_runtime(monkeypatch):
    seen = pin(monkeypatch, kit=True, exit_code=0)
    assert entry.main(["--config-dir", CONFIG_DIR]) == 0
    assert seen == {"kit": CONFIG_DIR}, "the v1.00 path must not also run"


def test_the_kit_runtimes_exit_code_is_the_processs(monkeypatch):
    pin(monkeypatch, kit=True, exit_code=1)
    assert entry.main(["--config-dir", CONFIG_DIR]) == 1


def test_without_kit_mode_the_v1_path_is_unchanged(monkeypatch):
    seen = pin(monkeypatch, kit=False)
    assert entry.main(["--config-dir", CONFIG_DIR]) == 0
    assert seen == {"agent": CONFIG_DIR}


def test_a_v1_technical_loss_still_reaches_the_caller(monkeypatch):
    """The error case the fork must not swallow (06-05, Gap 2)."""
    pin(monkeypatch, kit=False, outcome=Outcome.TECHNICAL_LOSS)
    assert entry.main(["--config-dir", CONFIG_DIR]) == entry.EXIT_TECHNICAL_LOSS


def test_check_config_still_reports_without_dispatching_anywhere(monkeypatch, capsys):
    seen = pin(monkeypatch, kit=True)
    assert entry.main(["--config-dir", CONFIG_DIR, "--check-config"]) == 0
    assert seen == {}, "--check-config starts no server on either wire"
    assert "role=police" in capsys.readouterr().out


def test_the_real_selector_reads_the_environment_then_the_file(monkeypatch):
    """Wired for real: the shipped config is pursuit-v1 until a human opts in."""
    monkeypatch.delenv(ENV_PROTOCOL, raising=False)
    assert entry.kit_selected(CONFIG_DIR) is False
    monkeypatch.setenv(ENV_PROTOCOL, KIT_PROTOCOL)
    assert entry.kit_selected(CONFIG_DIR) is True
