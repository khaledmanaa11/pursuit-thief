"""`scripts/kit_gateway.py` -- the parser, the settings lift, and the kit-mode gate.

Nothing here binds a port or opens a tunnel: `serve()` is the one function that
does either, and it is left to the live path. What IS asserted offline is the
part that has been wrong before in this repo -- which port the tunnel would be
raised on -- plus the two refusals a human meets first.

The shipped `config/police` directory is read, never written: these are the real
cited files, so a drift between `kit.json`'s gateway block and this script's
expectations fails here rather than on league day.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_SCRIPTS_DIR = Path(__file__).resolve().parents[3] / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from kit_gateway import (  # noqa: E402
    KIT_PROTOCOL,
    build_router,
    load_settings,
    main,
    parse_args,
)

CONFIG_DIR = Path(__file__).resolve().parents[3] / "config" / "police"


def test_parse_args_takes_a_config_dir():
    assert parse_args(["--config-dir", "config/thief"]).config_dir == "config/thief"


def test_parse_args_refuses_a_missing_config_dir():
    with pytest.raises(SystemExit):
        parse_args([])


def test_load_settings_aims_the_network_params_at_the_public_gateway_port():
    cfg, net = load_settings(CONFIG_DIR)
    assert net.port == cfg.gateway.public_port
    assert net.port != cfg.port_for("police"), "the seats keep their own private ports"
    assert (net.retry_count, net.host) == (3, "127.0.0.1"), "the shipped ladder is untouched"


def test_load_settings_refuses_a_directory_with_no_kit_config(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_settings(tmp_path)


def test_build_router_wires_one_client_per_seat_at_the_configured_urls():
    cfg, net = load_settings(CONFIG_DIR)
    router = build_router(cfg, net)
    assert router.our_group_id == cfg.group_id
    urls = {role: router.targets[role].url for role in ("police", "thief")}
    assert urls == {"police": cfg.gateway.police_url, "thief": cfg.gateway.thief_url}
    assert router.current_role is None, "a fresh gateway has no sub-game yet"


def test_main_refuses_a_config_that_is_not_in_kit_mode(capsys):
    cfg, _net = load_settings(CONFIG_DIR)
    if cfg.protocol == KIT_PROTOCOL:
        pytest.skip("kit mode is enabled on disk; the refusal path cannot be reached")
    assert main(["--config-dir", str(CONFIG_DIR)]) == 2
    assert "do not speak the kit wire" in capsys.readouterr().err
