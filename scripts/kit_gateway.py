"""Serve the team's ONE public kit URL in front of the two role processes.

    uv run python scripts/kit_gateway.py --config-dir config/police

WHAT IT DOES. Reads `<config-dir>/kit.json` for the gateway block (the public
port and the two internal seat URLs) and `security.json` for our `group_id`
(rule 45 -- the team code lives in exactly one file), binds the public port, and
forwards every inbound kit tool call to whichever seat owns the current
sub-game. With `PURSUIT_NGROK_DOMAIN` exported it also raises the tunnel for
that port and prints the exchange block the opponent needs; with the variable
unset `build_tunnel_manager` returns None and this is a plain loopback listener,
exactly as every other tunnel-aware entry point in this repo behaves.

THE TUNNEL POINTS AT THE PUBLIC PORT, NOT AT `network.json`'s. `TunnelManager`
tunnels `NetworkParams.port`, which for a role process is that process's own MCP
port; the gateway's port is `kit.json`'s `gateway.public_port`. `load_settings`
therefore hands back a `NetworkParams` with `port` replaced, so the retry ladder,
the host and the timeouts are still the shipped, cited ones and only the port --
already a configured value, from the other configured file -- is redirected.

IT REFUSES OUTSIDE KIT MODE. `kit.json`'s `protocol` selects which wire a role
process speaks; while it reads `pursuit-v1` the seats behind this gateway do not
answer the four kit tools at all, and a gateway forwarding into that is a public
address that silently drops a league series. `num_games_declared` is deliberately
NOT required here: the gateway signs nothing and declares nothing, so the rule-38
refusal belongs to the processes that send greetings, not to this proxy.

IT HOLDS NO GAME STATE. See `pursuit.kit.gateway`'s docstring; the log lines it
prints carry a tool name, a seat and a sub-game number, never a message body.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from dataclasses import replace
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "src"))

from pursuit.kit.client import KitPeerClient  # noqa: E402
from pursuit.kit.config import KitConfig, load_kit_config  # noqa: E402
from pursuit.kit.gateway import GatewayRouter, build_gateway_server  # noqa: E402
from pursuit.network.tunnel_wiring import build_tunnel_manager, run_with_tunnel  # noqa: E402
from pursuit.shared.network_config import NetworkParams, load_network_config  # noqa: E402
from pursuit.shared.roles import POLICE, THIEF  # noqa: E402

NETWORK_CONFIG_FILE = "network.json"
HTTP_TRANSPORT = "http"

#: The `kit.json` `protocol` value that means "this team plays the league kit".
#: A wire-shape token, not a quantity.
KIT_PROTOCOL = "reference-v3"

LISTENING_LINE = "=== PURSUIT KIT GATEWAY listening on http://{host}:{port}/mcp ==="
SEATS_LINE = "=== seats: police {police} | thief {thief} ==="
NOT_KIT_MODE = (
    "refusing: kit.json 'protocol' is {protocol!r}, so the seats behind this "
    "gateway do not speak the kit wire. Set it to {expected!r} before serving a "
    "public kit address."
)


def load_settings(config_dir: Path | str) -> tuple[KitConfig, NetworkParams]:
    """`(kit config, network params aimed at the PUBLIC port)` for one role dir.

    Raises
    ------
    FileNotFoundError, KeyError, TypeError, ValueError
        Whatever `load_kit_config` / `load_network_config` raise -- naming the
        offending file and key. Nothing here defaults a missing value.
    """
    directory = Path(config_dir)
    cfg = load_kit_config(directory)
    net = load_network_config(directory / NETWORK_CONFIG_FILE)
    return cfg, replace(net, port=cfg.gateway.public_port)


def build_router(cfg: KitConfig, net: NetworkParams) -> GatewayRouter:
    """A router with one `KitPeerClient` per seat, both on the shipped ladder."""
    targets = {
        role: KitPeerClient.from_network_params(cfg.gateway.url_for(role), net)
        for role in (POLICE, THIEF)
    }
    return GatewayRouter(cfg.group_id, targets)


async def serve(cfg: KitConfig, net: NetworkParams, config_dir: Path | str) -> None:
    """Bind the public port and forward until cancelled; tunnel if one is configured."""
    router = build_router(cfg, net)
    mcp = build_gateway_server(router)
    tunnel = build_tunnel_manager(config_dir, net)
    print(LISTENING_LINE.format(host=net.host, port=net.port))
    print(SEATS_LINE.format(police=cfg.gateway.police_url, thief=cfg.gateway.thief_url))

    async def body() -> None:
        try:
            await mcp.run_async(transport=HTTP_TRANSPORT, host=net.host, port=net.port)
        finally:
            await router.close()

    await run_with_tunnel(tunnel, body)


def parse_args(argv: list[str]) -> argparse.Namespace:
    """The whole CLI surface: one required `--config-dir`, no defaults."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--config-dir",
        required=True,
        help="config/police or config/thief -- both ship the same kit.json (D-77)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Exit 0 when the listener returns, 2 when this config is not in kit mode."""
    args = parse_args(sys.argv[1:] if argv is None else argv)
    cfg, net = load_settings(args.config_dir)
    if cfg.protocol != KIT_PROTOCOL:
        print(
            NOT_KIT_MODE.format(protocol=cfg.protocol, expected=KIT_PROTOCOL),
            file=sys.stderr,
        )
        return 2
    asyncio.run(serve(cfg, net, args.config_dir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
