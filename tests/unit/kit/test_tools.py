"""The kit tool surface, proven against a REAL in-process FastMCP round trip.

`Client(mcp)` is fastmcp's in-memory transport: same dispatch, same pydantic
schema validation, same `CallToolResult` -- no socket. The asymmetric argument
name (`payload` for `submit_audit`) is pinned from the advertised schema rather
than from our own constants, because that is what an opponent reads.
"""

from __future__ import annotations

import asyncio

import pytest
from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError

from pursuit.kit.tools import (
    ARG_MESSAGE,
    ARG_PAYLOAD,
    TOOL_NEGOTIATE,
    TOOL_RECEIVE_CONTROL,
    TOOL_RECEIVE_TURN,
    TOOL_SUBMIT_AUDIT,
    TOOLS,
    Inboxes,
    arg_name_for,
    build_kit_server,
    ok,
    register_kit_tools,
    require_wire_dict,
)

WIRED = {
    TOOL_NEGOTIATE: (ARG_MESSAGE, "agreements"),
    TOOL_RECEIVE_TURN: (ARG_MESSAGE, "turns"),
    TOOL_SUBMIT_AUDIT: (ARG_PAYLOAD, "audits"),
    TOOL_RECEIVE_CONTROL: (ARG_MESSAGE, "controls"),
}


def _served() -> tuple[FastMCP, Inboxes]:
    inboxes = Inboxes()
    mcp = build_kit_server("khm-mn17")
    register_kit_tools(mcp, inboxes)
    return mcp, inboxes


def test_arg_name_for_copies_the_kits_asymmetry():
    assert arg_name_for(TOOL_SUBMIT_AUDIT) == ARG_PAYLOAD
    for tool in (TOOL_NEGOTIATE, TOOL_RECEIVE_TURN, TOOL_RECEIVE_CONTROL):
        assert arg_name_for(tool) == ARG_MESSAGE


def test_arg_name_for_refuses_an_unknown_tool():
    with pytest.raises(KeyError, match="receive_move"):
        arg_name_for("receive_move")


def test_ok_is_a_fresh_dict_every_time():
    first, second = ok(), ok()
    assert first == {"ok": True} and first is not second
    first["ok"] = False
    assert ok() == {"ok": True}, "a shared module-level dict would have been mutated"


def test_queue_for_maps_each_tool_to_its_own_queue():
    inboxes = Inboxes()
    queues = [inboxes.queue_for(tool) for tool in TOOLS]
    assert queues == [inboxes.agreements, inboxes.turns, inboxes.audits, inboxes.controls]
    assert len({id(q) for q in queues}) == 4


def test_queue_for_refuses_an_unknown_tool():
    with pytest.raises(KeyError, match="handshake"):
        Inboxes().queue_for("handshake")


def test_drain_empties_every_queue_and_is_safe_when_already_empty():
    inboxes = Inboxes()
    inboxes.turns.put_nowait({"step": 1})
    inboxes.audits.put_nowait({"records": []})
    inboxes.drain()
    assert all(q.empty() for q in (inboxes.agreements, inboxes.turns, inboxes.audits,
                                  inboxes.controls))
    inboxes.drain()


def test_require_wire_dict_passes_an_object_through():
    payload = {"a": 1}
    assert require_wire_dict(payload, ARG_PAYLOAD, TOOL_SUBMIT_AUDIT) is payload


def test_require_wire_dict_refuses_a_non_object_naming_tool_and_argument():
    with pytest.raises(ToolError, match="submit_audit expects a JSON object as 'payload'"):
        require_wire_dict(["records"], ARG_PAYLOAD, TOOL_SUBMIT_AUDIT)


def test_build_kit_server_names_the_peer():
    assert build_kit_server("khm-mn17").name == "copthief-kit-khm-mn17"


def test_build_kit_server_refuses_an_empty_name():
    with pytest.raises(ValueError, match="non-empty"):
        build_kit_server("")


async def test_the_advertised_schema_carries_the_four_tools_and_the_asymmetry():
    mcp, _ = _served()
    async with Client(mcp) as client:
        advertised = {t.name: sorted(t.inputSchema["properties"]) for t in await client.list_tools()}
    assert set(advertised) == set(TOOLS)
    for tool, (arg, _queue) in WIRED.items():
        assert advertised[tool] == [arg], f"{tool} must take {arg!r} on the wire"


async def test_every_tool_enqueues_and_returns_ok_immediately():
    mcp, inboxes = _served()
    async with Client(mcp) as client:
        for tool, (arg, attr) in WIRED.items():
            sent = {"tool": tool}
            result = await asyncio.wait_for(client.call_tool(tool, {arg: sent}), timeout=5)
            assert result.data == {"ok": True}
            queue = getattr(inboxes, attr)
            assert queue.qsize() == 1 and queue.get_nowait() == sent


async def test_a_non_object_argument_is_refused_and_nothing_is_enqueued():
    mcp, inboxes = _served()
    async with Client(mcp) as client:
        with pytest.raises(ToolError):
            await client.call_tool(TOOL_RECEIVE_TURN, {ARG_MESSAGE: "not-an-object"})
    assert inboxes.turns.empty()


async def test_the_handler_body_itself_refuses_a_non_object():
    """Reached directly, past pydantic: the gateway forwards decoded dicts."""
    mcp, inboxes = _served()
    tool = await mcp.get_tool(TOOL_NEGOTIATE)
    with pytest.raises(ToolError, match="negotiate expects a JSON object"):
        await tool.fn(["greeting"])
    assert inboxes.agreements.empty(), "nothing may be enqueued before validation passes"
