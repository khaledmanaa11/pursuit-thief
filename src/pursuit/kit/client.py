"""The kit wire's outbound half: the four calls, delivered at-least-once.

A port of the reference kit's ``sparring/transport/client.py`` onto our own
async stack and our own measured retry ladder.

Two facts from the kit are copied because they cost a series when they are not:

* MCP over streamable HTTP is **session-oriented**. A bare ``tools/call``
  without an established session is answered ``400 Missing session ID``, which
  reads like an unreachable peer and is not one -- so the session is HELD OPEN
  here rather than re-established per call.
* A held session can die legitimately mid-series: an opponent that plays each
  sub-game in its own process tears the session down at every sub-game
  boundary. That is an ordinary boundary event, not an unreachable peer, so a
  failed attempt drops the session and the next attempt rebuilds it. The kit
  allows exactly one such rebuild; we allow ``retry_count`` of them, with
  ``backoff_seconds`` between attempts -- the same NetworkParams ladder every
  other outgoing call in this repo uses (Table 19 rows 3/4/6), never widened.

Retrying a push is what makes delivery at-least-once, and at-least-once is safe
here only because the receiver absorbs duplicates by commit (``pursuit.kit.inbox``).

A ``ToolError`` is re-raised unretried: it is the peer's application-level
rejection of our message, not a transport failure, so a retry would repeat a
refusal and burn the budget (the same rule ``network/deadline.py`` follows).
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Awaitable, Callable

from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
from fastmcp.exceptions import ToolError

from pursuit.kit.tools import (
    TOOL_NEGOTIATE,
    TOOL_RECEIVE_CONTROL,
    TOOL_RECEIVE_TURN,
    TOOL_SUBMIT_AUDIT,
    arg_name_for,
)

#: Builds one fresh MCP session object (an async context manager exposing
#: ``call_tool``). Injected so tests never open a socket.
ClientFactory = Callable[[], object]
Sleeper = Callable[[float], Awaitable[None]]


class PeerUnreachable(RuntimeError):  # noqa: N818 -- the kit's own public name, kept for parity
    """The whole ladder was spent and the opponent never accepted the call."""


def build_mcp_client(url: str, response_timeout: float) -> Client:
    """A fresh ``fastmcp.Client`` for *url* with an EXPLICIT transport.

    A bare ``Client(url_string)`` infers a transport with no headers at all
    (fastmcp 3.4.5 ``inference.py``); constructing the transport by hand keeps
    the one seam where headers can later be added.
    """
    if not url:
        raise ValueError("build_mcp_client needs a non-empty opponent URL")
    return Client(StreamableHttpTransport(url), timeout=response_timeout)


def reply_dict(result: object, tool: str) -> dict:
    """The tool's reply as a plain dict (``CallToolResult.data`` when present).

    A non-object reply is a protocol deviation by the peer, not unreachability,
    so it raises ``TypeError`` naming the tool instead of being retried or
    quietly replaced by a synthesized ``{"ok": True}``.
    """
    data = getattr(result, "data", result)
    if not isinstance(data, dict):
        raise TypeError(f"{tool} replied with {type(data).__name__}, expected a JSON object")
    return data


class KitPeerClient:
    """The four outbound kit calls against one opponent URL."""

    def __init__(
        self,
        url: str,
        *,
        response_timeout: float,
        retry_count: int,
        backoff_seconds: float,
        client_factory: ClientFactory | None = None,
        sleep: Sleeper = asyncio.sleep,
    ) -> None:
        if retry_count < 0:
            raise ValueError(f"retry_count must be >= 0, got {retry_count}")
        self.url = url
        self.response_timeout = response_timeout
        self.retry_count = retry_count
        self.backoff_seconds = backoff_seconds
        self._factory: ClientFactory = client_factory or (
            lambda: build_mcp_client(url, response_timeout)
        )
        self._sleep = sleep
        self._session: object | None = None

    @classmethod
    def from_network_params(cls, url: str, net: object, **kwargs: object) -> KitPeerClient:
        """Build from a `NetworkParams`: the ladder is read, never re-derived."""
        return cls(
            url,
            response_timeout=net.response_timeout,
            retry_count=net.retry_count,
            backoff_seconds=net.backoff_seconds,
            **kwargs,
        )

    async def _ensure_session(self) -> object:
        """The held session, opened on first use."""
        if self._session is None:
            session = self._factory()
            await session.__aenter__()
            self._session = session
        return self._session

    async def _drop_session(self) -> None:
        """Forget the session, closing best-effort: a dead one cannot be closed cleanly."""
        session, self._session = self._session, None
        if session is None:
            return
        # Closing is best-effort: the retry, not the close, is the real repair.
        with contextlib.suppress(Exception):
            await session.__aexit__(None, None, None)

    async def _call(self, tool: str, argument: dict) -> dict:
        attempts = self.retry_count + 1
        last: Exception | None = None
        for attempt in range(attempts):
            try:
                session = await self._ensure_session()
                raw = await session.call_tool(tool, {arg_name_for(tool): argument})
            except ToolError:
                raise
            except Exception as exc:
                last = exc
                await self._drop_session()
                if attempt + 1 < attempts:
                    await self._sleep(self.backoff_seconds)
            else:
                return reply_dict(raw, tool)
        raise PeerUnreachable(
            f"{tool} -> {self.url} failed on all {attempts} attempts; "
            f"last {type(last).__name__}: {last}"
        )

    async def negotiate(self, msg: dict) -> dict:
        """Push our signed greeting to the opponent's ``negotiate``."""
        return await self._call(TOOL_NEGOTIATE, msg)

    async def send_turn(self, msg: dict) -> dict:
        """Push one half-turn to the opponent's ``receive_turn``."""
        return await self._call(TOOL_RECEIVE_TURN, msg)

    async def send_audit(self, payload: dict) -> dict:
        """Push our end-of-sub-game reveal to ``submit_audit`` (arg name ``payload``)."""
        return await self._call(TOOL_SUBMIT_AUDIT, payload)

    async def send_control(self, msg: dict) -> dict:
        """Push a control signal to ``receive_control``. Never relied upon."""
        return await self._call(TOOL_RECEIVE_CONTROL, msg)

    async def close(self) -> None:
        """Release the held session. Idempotent."""
        await self._drop_session()
