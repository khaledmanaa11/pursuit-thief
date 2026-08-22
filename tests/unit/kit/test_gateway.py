"""`GatewayRouter`'s forwarding and the four public tools it puts on the wire.

No socket and no role process: both seats are `FakeSeat`s that record what they
were handed, so "the turn went to the thief" is a measurement rather than a
claim. `Client(mcp)` is fastmcp's in-memory transport -- same dispatch and the
same pydantic validation as the real listener, no port.

The decision itself lives in `test_gateway_routing.py`; this file is about what
happens to a message once the decision is made, including the three ways the
gateway answers `{"ok": False}` instead of raising.
"""

from __future__ import annotations

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from pursuit.kit.client import PeerUnreachable
from pursuit.kit.gateway import GatewayRouter, build_gateway_server
from pursuit.kit.gateway_routing import NO_CURRENT, refusal
from pursuit.kit.outcome import Role
from pursuit.kit.tools import (
    ARG_MESSAGE,
    ARG_PAYLOAD,
    TOOL_NEGOTIATE,
    TOOL_RECEIVE_CONTROL,
    TOOL_RECEIVE_TURN,
    TOOL_SUBMIT_AUDIT,
    TOOLS,
)
from tests.unit.kit.gateway_fixtures import AFTER_US, OURS, FakeSeat, build, greeting

WIRED = {
    TOOL_NEGOTIATE: ARG_MESSAGE,
    TOOL_RECEIVE_TURN: ARG_MESSAGE,
    TOOL_SUBMIT_AUDIT: ARG_PAYLOAD,
    TOOL_RECEIVE_CONTROL: ARG_MESSAGE,
}


async def test_a_greeting_is_forwarded_to_the_scheduled_seat_and_remembered():
    router, seats, lines = build()
    body = greeting(AFTER_US, 2)
    assert await router.route_negotiate(body) == {"ok": True, "seat": TOOL_NEGOTIATE}
    assert seats[Role.THIEF.value].calls == [(TOOL_NEGOTIATE, body)]
    assert seats[Role.POLICE.value].calls == []
    assert (router.current_role, router.current_sub_game) == (Role.THIEF, 2)
    assert lines == ["kit gateway: negotiate -> our thief seat (sub-game 2)"]


async def test_turn_audit_and_control_all_follow_the_remembered_seat():
    router, seats, _ = build()
    await router.route_negotiate(greeting(AFTER_US, 1))
    await router.route_turn({"step": 1})
    await router.route_audit({"records": []})
    await router.route_control({"kind": "status"})
    assert [tool for tool, _ in seats[Role.POLICE.value].calls] == list(TOOLS)
    assert seats[Role.THIEF.value].calls == []


async def test_a_second_greeting_moves_the_seat_for_the_next_sub_game():
    router, seats, _ = build()
    await router.route_negotiate(greeting(AFTER_US, 1))
    await router.route_negotiate(greeting(AFTER_US, 2))
    await router.route_turn({"step": 1})
    assert router.current_role is Role.THIEF
    assert [tool for tool, _ in seats[Role.THIEF.value].calls] == [
        TOOL_NEGOTIATE, TOOL_RECEIVE_TURN,
    ]


async def test_before_any_greeting_every_other_tool_is_refused_not_forwarded():
    router, seats, lines = build()
    for call in (router.route_turn, router.route_audit, router.route_control):
        assert await call({"anything": 1}) == refusal(NO_CURRENT)
    assert all(seat.calls == [] for seat in seats.values())
    assert lines == [
        f"kit gateway: refused {tool} -- {NO_CURRENT}"
        for tool in (TOOL_RECEIVE_TURN, TOOL_SUBMIT_AUDIT, TOOL_RECEIVE_CONTROL)
    ]


async def test_an_unroutable_greeting_is_refused_and_leaves_the_seat_unchanged():
    router, seats, lines = build()
    reply = await router.route_negotiate({"terms": {}})
    assert reply["ok"] is False and "unroutable greeting" in reply["refused"]
    assert router.current_role is None and all(s.calls == [] for s in seats.values())
    assert lines == ["kit gateway: refused negotiate -- unroutable greeting"]


async def test_a_dead_seat_becomes_a_refusal_carrying_only_the_failure_type():
    router, _seats, lines = build(police_dead=PeerUnreachable("negotiate -> boom"))
    reply = await router.route_negotiate(greeting(AFTER_US, 1))
    assert reply == refusal("negotiate to our police seat failed: PeerUnreachable")
    assert "boom" not in " ".join(lines), "the log must not echo the inner failure text"
    assert router.current_role is Role.POLICE, "the wire's decision still stands"


async def test_no_log_line_ever_carries_a_message_body():
    router, _seats, lines = build()
    secret = "commit-abc123"
    await router.route_negotiate(greeting(AFTER_US, 1, nonce=secret))
    await router.route_turn({"commit": secret, "hint": secret})
    assert secret not in " ".join(lines)


async def test_close_releases_both_seats():
    router, seats, _ = build()
    await router.close()
    assert [seat.closed for seat in seats.values()] == [1, 1]


def test_the_router_refuses_an_empty_group_id_or_a_missing_seat():
    both = {Role.POLICE.value: FakeSeat(), Role.THIEF.value: FakeSeat()}
    with pytest.raises(ValueError, match="our own group id"):
        GatewayRouter("", both)
    with pytest.raises(KeyError, match="thief"):
        GatewayRouter(OURS, {Role.POLICE.value: FakeSeat()})


async def test_the_public_server_advertises_the_four_tools_with_the_kit_arg_names():
    router, _seats, _ = build()
    mcp = build_gateway_server(router)
    assert mcp.name == f"copthief-kit-gateway-{OURS}"
    async with Client(mcp) as client:
        advertised = {
            tool.name: sorted(tool.inputSchema["properties"])
            for tool in await client.list_tools()
        }
    assert set(advertised) == set(TOOLS)
    for tool, arg in WIRED.items():
        assert advertised[tool] == [arg], f"{tool} must take {arg!r} on the wire"


async def test_a_call_through_the_public_server_reaches_the_scheduled_seat():
    router, seats, _ = build()
    mcp = build_gateway_server(router)
    async with Client(mcp) as client:
        greeted = await client.call_tool(TOOL_NEGOTIATE, {ARG_MESSAGE: greeting(AFTER_US, 1)})
        audited = await client.call_tool(TOOL_SUBMIT_AUDIT, {ARG_PAYLOAD: {"records": []}})
    assert greeted.data == {"ok": True, "seat": TOOL_NEGOTIATE}
    assert audited.data == {"ok": True, "seat": TOOL_SUBMIT_AUDIT}
    assert [tool for tool, _ in seats[Role.POLICE.value].calls] == [
        TOOL_NEGOTIATE, TOOL_SUBMIT_AUDIT,
    ]


async def test_the_public_server_refuses_a_non_object_argument():
    router, seats, _ = build()
    tool = await build_gateway_server(router).get_tool(TOOL_RECEIVE_TURN)
    with pytest.raises(ToolError, match="receive_turn expects a JSON object"):
        await tool.fn("not-an-object")
    assert all(seat.calls == [] for seat in seats.values())
