"""The kit wire's inbound half: four FastMCP tools that validate, enqueue, return.

A port of the reference kit's ``sparring/transport/server.py`` onto our own
``asyncio.Queue`` inboxes. Three things are copied verbatim because an opponent
compares them against the reference, not against us:

* the tool names ``negotiate`` / ``receive_turn`` / ``submit_audit`` /
  ``receive_control``;
* the argument-name asymmetry -- ``submit_audit`` takes ``payload``, the other
  three take ``message``. The kit calls this "load-bearing": a peer that sends
  ``message`` to ``submit_audit`` gets a schema error at the one moment both
  sides are trying to agree on a result. ``arg_name_for`` is the single place
  that knows it, and ``client.py`` imports it rather than repeating the ternary;
* the reply ``{"ok": True}``.

Every handler is ``async def`` on purpose (RESEARCH Pitfall 2: FastMCP 3.4.5
dispatches a plain ``def`` body to a worker threadpool, which cannot safely
touch a main-loop ``asyncio.Queue``), and every handler does exactly three
things -- validate, enqueue, return. None of them waits for game progress: two
peers each awaiting the other inside a handler is an instant deadlock, and it is
the highest-severity failure available in this design.

This module is ADDITIVE. It does not touch ``pursuit.network.tools``, which
carries the unrelated v1.00 nine-tool surface.
"""

from __future__ import annotations

import asyncio

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError

TOOL_NEGOTIATE = "negotiate"
TOOL_RECEIVE_TURN = "receive_turn"
TOOL_SUBMIT_AUDIT = "submit_audit"
TOOL_RECEIVE_CONTROL = "receive_control"
#: The four tool names, in the kit's own order (``transport/client.py:24``).
TOOLS = (TOOL_NEGOTIATE, TOOL_RECEIVE_TURN, TOOL_SUBMIT_AUDIT, TOOL_RECEIVE_CONTROL)

ARG_MESSAGE = "message"
ARG_PAYLOAD = "payload"

OK_KEY = "ok"
SERVER_NAME_PREFIX = "copthief-kit-"


def arg_name_for(tool: str) -> str:
    """The wire argument name *tool* takes -- the kit's single ternary, copied.

    Raises ``KeyError`` naming the offending value for anything outside `TOOLS`,
    so a typo becomes a loud failure here rather than a schema error at the peer.
    """
    if tool not in TOOLS:
        raise KeyError(f"unknown kit tool {tool!r}; expected one of {TOOLS}")
    return ARG_PAYLOAD if tool == TOOL_SUBMIT_AUDIT else ARG_MESSAGE


def ok() -> dict[str, bool]:
    """A FRESH ``{"ok": True}`` -- never one shared mutable module-level dict."""
    return {OK_KEY: True}


def require_wire_dict(value: object, arg: str, tool: str) -> dict:
    """Return *value* if it is a JSON object; otherwise raise `ToolError`.

    FastMCP's own pydantic validation already refuses a non-object for a ``dict``
    parameter, so this is a second gate rather than the only one -- it is what
    keeps the guarantee true for a caller that reaches a handler body directly
    (the gateway forwards decoded dicts), and it names the tool and the argument
    the way an opponent's operator can act on.
    """
    if not isinstance(value, dict):
        raise ToolError(
            f"{tool} expects a JSON object as {arg!r}, got {type(value).__name__}"
        )
    return value


class Inboxes:
    """One peer's four queues. A handler's whole job is to validate, enqueue, return.

    Constructed per role process (never module-level, never shared between the
    police and thief processes -- standing rule 2).
    """

    def __init__(self) -> None:
        self.agreements: asyncio.Queue = asyncio.Queue()
        self.turns: asyncio.Queue = asyncio.Queue()
        self.audits: asyncio.Queue = asyncio.Queue()
        self.controls: asyncio.Queue = asyncio.Queue()

    def queue_for(self, tool: str) -> asyncio.Queue:
        """The queue *tool* feeds. Raises ``KeyError`` for any other name."""
        queues = {
            TOOL_NEGOTIATE: self.agreements,
            TOOL_RECEIVE_TURN: self.turns,
            TOOL_SUBMIT_AUDIT: self.audits,
            TOOL_RECEIVE_CONTROL: self.controls,
        }
        if tool not in queues:
            raise KeyError(f"unknown kit tool {tool!r}; expected one of {TOOLS}")
        return queues[tool]

    def drain(self) -> None:
        """Discard everything queued: a settled seat stops accepting between sub-games."""
        for queue in (self.agreements, self.turns, self.audits, self.controls):
            while not queue.empty():
                queue.get_nowait()


async def _enqueue(inboxes: Inboxes, tool: str, arg: str, value: object) -> dict:
    """Validate then enqueue. Nothing reaches a queue before the check passes."""
    await inboxes.queue_for(tool).put(require_wire_dict(value, arg, tool))
    return ok()


def register_kit_tools(mcp: FastMCP, inboxes: Inboxes) -> None:
    """Attach the four kit handlers to *mcp*, closing over *inboxes*.

    Takes the server as an argument: there is no module-level FastMCP here, so
    two role processes in one interpreter could never share a surface.
    """

    @mcp.tool
    async def negotiate(message: dict) -> dict:
        """Receive the opponent's signed game agreement."""
        return await _enqueue(inboxes, TOOL_NEGOTIATE, ARG_MESSAGE, message)

    @mcp.tool
    async def receive_turn(message: dict) -> dict:
        """Receive the opponent's turn message (one per half-turn)."""
        return await _enqueue(inboxes, TOOL_RECEIVE_TURN, ARG_MESSAGE, message)

    @mcp.tool
    async def submit_audit(payload: dict) -> dict:
        """Receive the opponent's end-of-game audit reveal (records + nonces)."""
        return await _enqueue(inboxes, TOOL_SUBMIT_AUDIT, ARG_PAYLOAD, payload)

    @mcp.tool
    async def receive_control(message: dict) -> dict:
        """Receive an opponent control signal (enable / status / restart / quit)."""
        return await _enqueue(inboxes, TOOL_RECEIVE_CONTROL, ARG_MESSAGE, message)


def build_kit_server(name: str) -> FastMCP:
    """A bare kit FastMCP app named ``copthief-kit-<name>``; no tools attached yet.

    Host and port are NOT passed here -- FastMCP 3.4.5 rejects both in the
    constructor (peer_runtime Pitfall 1); they belong to ``run_async``.
    """
    if not name:
        raise ValueError("build_kit_server needs a non-empty peer name")
    return FastMCP(f"{SERVER_NAME_PREFIX}{name}")
