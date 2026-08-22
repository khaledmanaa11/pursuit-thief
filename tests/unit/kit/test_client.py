"""KitPeerClient: the argument asymmetry, the ladder, and what is NOT retried.

No socket is opened anywhere here: the session is a fake async context manager
injected through `client_factory`, and the backoff is a fake `sleep` that
records what it was asked to wait rather than waiting. That is what lets the
ladder be asserted by measurement (attempts, rebuilds, sleeps) instead of by
elapsed wall-clock.
"""

from __future__ import annotations

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from pursuit.kit.client import KitPeerClient, PeerUnreachable, build_mcp_client, reply_dict
from pursuit.kit.tools import ARG_MESSAGE, ARG_PAYLOAD, TOOL_SUBMIT_AUDIT
from pursuit.shared.network_config import NetworkParams

URL = "http://127.0.0.1:8011/mcp"


class FakeResult:
    """Stands in for fastmcp's CallToolResult: the reply lives on `.data`."""

    def __init__(self, data: object) -> None:
        self.data = data


class FakeSession:
    """One MCP session. Raises the next scripted failure, else replies `reply`."""

    def __init__(self, failures: list, reply: object) -> None:
        self.failures = failures
        self.reply = reply
        self.calls: list[tuple] = []
        self.entered = 0
        self.exited = 0

    async def __aenter__(self) -> FakeSession:
        self.entered += 1
        return self

    async def __aexit__(self, *exc_info: object) -> bool:
        self.exited += 1
        return False

    async def call_tool(self, tool: str, args: dict) -> FakeResult:
        self.calls.append((tool, args))
        if self.failures:
            raise self.failures.pop(0)
        return FakeResult(self.reply)


def build(failures: list | None = None, *, retry_count: int = 2,
          reply: object = None) -> tuple[KitPeerClient, list, list]:
    """A client whose sessions and sleeps are recorded. Returns (client, sessions, slept)."""
    scripted = list(failures or [])
    sessions: list[FakeSession] = []
    slept: list[float] = []

    def factory() -> FakeSession:
        session = FakeSession(scripted, {"ok": True} if reply is None else reply)
        sessions.append(session)
        return session

    async def sleep(seconds: float) -> None:
        slept.append(seconds)

    peer = KitPeerClient(URL, response_timeout=30, retry_count=retry_count,
                         backoff_seconds=5, client_factory=factory, sleep=sleep)
    return peer, sessions, slept


async def test_each_call_uses_the_kits_own_argument_name():
    peer, sessions, _ = build()
    assert await peer.negotiate({"greeting": 1}) == {"ok": True}
    await peer.send_turn({"step": 1})
    await peer.send_audit({"records": []})
    await peer.send_control({"kind": "status"})
    assert [call[0] for call in sessions[0].calls] == [
        "negotiate", "receive_turn", "submit_audit", "receive_control",
    ]
    assert [sorted(call[1]) for call in sessions[0].calls] == [
        [ARG_MESSAGE], [ARG_MESSAGE], [ARG_PAYLOAD], [ARG_MESSAGE],
    ]


async def test_the_session_is_held_open_across_calls():
    peer, sessions, _ = build()
    await peer.negotiate({"a": 1})
    await peer.send_turn({"b": 2})
    assert len(sessions) == 1 and sessions[0].entered == 1


async def test_a_transport_failure_retries_the_same_call_on_a_rebuilt_session():
    peer, sessions, slept = build([ConnectionError("boom"), ConnectionError("boom")])
    assert await peer.send_turn({"step": 4}) == {"ok": True}
    assert len(sessions) == 3, "each failed attempt drops the session and rebuilds it"
    assert [s.exited for s in sessions] == [1, 1, 0]
    assert slept == [5, 5], "one backoff between attempts, never after the last"
    assert sessions[2].calls[0][1] == {ARG_MESSAGE: {"step": 4}}, "the SAME message is resent"


async def test_the_ladder_is_exhausted_into_peer_unreachable():
    failures = [ConnectionError("down")] * 3
    peer, sessions, slept = build(failures, retry_count=2)
    with pytest.raises(PeerUnreachable, match="receive_turn -> .*failed on all 3 attempts"):
        await peer.send_turn({"step": 1})
    assert len(sessions) == 3 and slept == [5, 5]


async def test_retry_count_zero_makes_exactly_one_attempt():
    peer, sessions, slept = build([ConnectionError("down")], retry_count=0)
    with pytest.raises(PeerUnreachable, match="ConnectionError: down"):
        await peer.negotiate({"a": 1})
    assert len(sessions) == 1 and slept == []


async def test_a_tool_error_is_an_answer_not_a_transport_failure_so_it_is_not_retried():
    peer, sessions, slept = build([ToolError("submit_audit expects a JSON object")])
    with pytest.raises(ToolError):
        await peer.send_audit({"records": []})
    assert len(sessions) == 1 and slept == []


async def test_a_non_object_reply_raises_type_error_without_retrying():
    peer, sessions, slept = build(reply="ok")
    with pytest.raises(TypeError, match="negotiate replied with str"):
        await peer.negotiate({"a": 1})
    assert len(sessions) == 1 and slept == []


async def test_close_releases_the_session_and_is_idempotent():
    peer, sessions, _ = build()
    await peer.negotiate({"a": 1})
    await peer.close()
    await peer.close()
    assert sessions[0].exited == 1
    await peer.negotiate({"a": 2})
    assert len(sessions) == 2, "a closed client opens a fresh session on next use"


def test_reply_dict_unwraps_call_tool_result_and_refuses_a_non_object():
    assert reply_dict(FakeResult({"ok": True}), "negotiate") == {"ok": True}
    with pytest.raises(TypeError, match="submit_audit replied with list"):
        reply_dict(FakeResult([1]), TOOL_SUBMIT_AUDIT)


def test_from_network_params_reads_the_ladder_it_is_given():
    net = NetworkParams(host="127.0.0.1", port=8011, opponent_url=URL, response_timeout=30,
                        watchdog_threshold=60, retry_count=3, backoff_seconds=5,
                        watchdog_poll_seconds=1)
    peer = KitPeerClient.from_network_params(URL, net)
    assert (peer.retry_count, peer.backoff_seconds, peer.response_timeout) == (3, 5, 30)


def test_a_negative_retry_count_is_refused():
    with pytest.raises(ValueError, match="retry_count must be >= 0"):
        KitPeerClient(URL, response_timeout=30, retry_count=-1, backoff_seconds=5)


def test_build_mcp_client_needs_a_url():
    assert isinstance(build_mcp_client(URL, 30.0), Client)
    with pytest.raises(ValueError, match="non-empty opponent URL"):
        build_mcp_client("", 30.0)
