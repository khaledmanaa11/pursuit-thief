"""Fakes and group ids shared by the three gateway test files.

Not a test module (no `test_` prefix), on the precedent `tests/unit/kit/
locks_vectors.py` set: the gateway's tests were split at the Segal Table 5
150-code-line ceiling and would otherwise carry three copies of the same seat
double.

`khm-mn17` sorts BEFORE `zz-team` and AFTER `aa-team`, which is the whole reason
those two opponents exist here: the same greeting number routes to opposite
seats depending only on the opponent's group id.
"""

from __future__ import annotations

from pursuit.kit.gateway import GatewayRouter
from pursuit.kit.outcome import Role
from pursuit.kit.tools import (
    TOOL_NEGOTIATE,
    TOOL_RECEIVE_CONTROL,
    TOOL_RECEIVE_TURN,
    TOOL_SUBMIT_AUDIT,
)

OURS = "khm-mn17"
AFTER_US = "zz-team"
BEFORE_US = "aa-team"


class FakeSeat:
    """One internal role process. Records every forwarded call; may be dead."""

    def __init__(self, dead: Exception | None = None) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.dead = dead
        self.closed = 0

    async def _record(self, tool: str, body: dict) -> dict:
        self.calls.append((tool, body))
        if self.dead is not None:
            raise self.dead
        return {"ok": True, "seat": tool}

    async def negotiate(self, msg: dict) -> dict:
        return await self._record(TOOL_NEGOTIATE, msg)

    async def send_turn(self, msg: dict) -> dict:
        return await self._record(TOOL_RECEIVE_TURN, msg)

    async def send_audit(self, payload: dict) -> dict:
        return await self._record(TOOL_SUBMIT_AUDIT, payload)

    async def send_control(self, msg: dict) -> dict:
        return await self._record(TOOL_RECEIVE_CONTROL, msg)

    async def close(self) -> None:
        self.closed += 1


def build(police_dead: Exception | None = None) -> tuple[GatewayRouter, dict, list[str]]:
    """`(router, seats by role value, recorded log lines)` over two fake seats."""
    seats = {Role.POLICE.value: FakeSeat(police_dead), Role.THIEF.value: FakeSeat()}
    lines: list[str] = []
    return GatewayRouter(OURS, seats, log=lines.append), seats, lines


def greeting(their_group: str, number: int | None = 1, **extra: object) -> dict:
    """A minimal inbound greeting; `number=None` omits `sub_game_number` entirely."""
    body = {"group_id": their_group, "terms": {}, "signature": "sig", **extra}
    if number is not None:
        body["sub_game_number"] = number
    return body
