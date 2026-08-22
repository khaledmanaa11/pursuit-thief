"""The ONE public URL an opponent dials, in front of our two role processes.

The league gives each team a single address, and standing rule 2 gives us two
processes that may not share runtime state. The gateway resolves that: it is a
stateless proxy that speaks the four kit tools outward and forwards each call
inward to whichever seat owns the current sub-game.

IT HOLDS NO GAME STATE AND IT IS NOT A REFEREE. It never opens a commit, never
reads a hint, never sees a position; the only thing it remembers between calls
is WHICH SEAT the last greeting selected -- a routing fact, not a game fact.
That is also why the bodies never reach the log (`decision_line`).

THE SCHEDULE IS DERIVED, NOT CONFIGURED. Every greeting carries the opponent's
group id and the sub-game number, and `gateway_routing.route_for_greeting` turns
those into a seat with the same two functions the role processes use. A greeting
that cannot be routed is REFUSED, not guessed at.

NOTHING RAISES OUT OF A HANDLER. Every tool in this wire answers `{"ok": True}`,
so a refusal has to travel as a value; a dead internal seat, an unroutable
greeting or a turn arriving before any greeting all become
`{"ok": False, "refused": ...}` and a log line. A gateway that crashes takes the
team's only public address down with it.
"""

from __future__ import annotations

from collections.abc import Callable

from fastmcp import FastMCP

from pursuit.kit.client import KitPeerClient
from pursuit.kit.gateway_routing import (
    NO_CURRENT,
    decision_line,
    refusal,
    route_for_greeting,
)
from pursuit.kit.outcome import Role
from pursuit.kit.tools import (
    ARG_MESSAGE,
    ARG_PAYLOAD,
    TOOL_NEGOTIATE,
    TOOL_RECEIVE_CONTROL,
    TOOL_RECEIVE_TURN,
    TOOL_SUBMIT_AUDIT,
    build_kit_server,
    require_wire_dict,
)

#: Where a routing decision is written. `print` by default (the console IS the
#: retained evidence for a league round); injected in tests so the lines assert.
Logger = Callable[[str], None]

GATEWAY_NAME_PREFIX = "gateway-"

#: The `KitPeerClient` method that carries each inbound tool onward. Named once
#: so the argument asymmetry (`payload` for `submit_audit`) stays owned by
#: `kit/tools.arg_name_for` and is never re-decided here.
SENDERS = {
    TOOL_NEGOTIATE: "negotiate",
    TOOL_RECEIVE_TURN: "send_turn",
    TOOL_SUBMIT_AUDIT: "send_audit",
    TOOL_RECEIVE_CONTROL: "send_control",
}


class GatewayRouter:
    """Forwards the four kit tools to the seat that owns the current sub-game."""

    def __init__(
        self,
        our_group_id: str,
        targets: dict[str, KitPeerClient],
        *,
        log: Logger = print,
    ) -> None:
        if not our_group_id:
            raise ValueError("the gateway needs our own group id to derive the schedule")
        missing = [role.value for role in Role if role.value not in targets]
        if missing:
            raise KeyError(f"gateway targets carry no client for {missing}")
        self.our_group_id = our_group_id
        self.targets = dict(targets)
        self._log = log
        self._current: Role | None = None
        self._sub_game: int | None = None

    @property
    def current_role(self) -> Role | None:
        """The seat the last routable greeting selected, or None before one arrives."""
        return self._current

    @property
    def current_sub_game(self) -> int | None:
        """The sub-game number that selection came from, or None."""
        return self._sub_game

    async def route_negotiate(self, message: dict) -> dict:
        """Derive the seat from the greeting, remember it, and forward the greeting.

        The seat is remembered BEFORE the forward: an internal process that is
        slow to come up does not invalidate a decision the wire already made.
        """
        try:
            role, number = route_for_greeting(self.our_group_id, message)
        except (KeyError, TypeError, ValueError) as exc:
            self._log(f"kit gateway: refused {TOOL_NEGOTIATE} -- unroutable greeting")
            return refusal(f"unroutable greeting: {exc}")
        self._current, self._sub_game = role, number
        return await self._forward(TOOL_NEGOTIATE, role, message)

    async def route_turn(self, message: dict) -> dict:
        """Forward one half-turn to the current seat."""
        return await self._route_current(TOOL_RECEIVE_TURN, message)

    async def route_audit(self, payload: dict) -> dict:
        """Forward an end-of-sub-game reveal to the current seat."""
        return await self._route_current(TOOL_SUBMIT_AUDIT, payload)

    async def route_control(self, message: dict) -> dict:
        """Forward a control signal to the current seat."""
        return await self._route_current(TOOL_RECEIVE_CONTROL, message)

    async def _route_current(self, tool: str, payload: dict) -> dict:
        role = self._current
        if role is None:
            self._log(f"kit gateway: refused {tool} -- {NO_CURRENT}")
            return refusal(NO_CURRENT)
        return await self._forward(tool, role, payload)

    async def _forward(self, tool: str, role: Role, payload: dict) -> dict:
        """One inward call. Any failure becomes a refusal naming only its TYPE."""
        self._log(decision_line(tool, role, self._sub_game))
        send = getattr(self.targets[role.value], SENDERS[tool])
        try:
            return await send(payload)
        except Exception as exc:
            reason = f"{tool} to our {role.value} seat failed: {type(exc).__name__}"
            self._log(f"kit gateway: {reason}")
            return refusal(reason)

    async def close(self) -> None:
        """Release both held sessions. Idempotent, like `KitPeerClient.close`."""
        for client in self.targets.values():
            await client.close()


def build_gateway_server(router: GatewayRouter) -> FastMCP:
    """The public FastMCP app: the four kit tools, with the kit's own arg names."""

    mcp = build_kit_server(f"{GATEWAY_NAME_PREFIX}{router.our_group_id}")

    @mcp.tool
    async def negotiate(message: dict) -> dict:
        """Receive the opponent's signed game agreement."""
        return await router.route_negotiate(
            require_wire_dict(message, ARG_MESSAGE, TOOL_NEGOTIATE)
        )

    @mcp.tool
    async def receive_turn(message: dict) -> dict:
        """Receive the opponent's turn message."""
        return await router.route_turn(
            require_wire_dict(message, ARG_MESSAGE, TOOL_RECEIVE_TURN)
        )

    @mcp.tool
    async def submit_audit(payload: dict) -> dict:
        """Receive the opponent's end-of-game audit reveal (records + nonces)."""
        return await router.route_audit(
            require_wire_dict(payload, ARG_PAYLOAD, TOOL_SUBMIT_AUDIT)
        )

    @mcp.tool
    async def receive_control(message: dict) -> dict:
        """Receive an opponent control signal (enable / status / restart / quit)."""
        return await router.route_control(
            require_wire_dict(message, ARG_MESSAGE, TOOL_RECEIVE_CONTROL)
        )

    return mcp
