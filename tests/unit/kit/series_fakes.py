"""Two seats, one process, no sockets -- the doubles every series test shares.

Not a `test_*.py` module, so pytest collects nothing from it (the `turn_fakes.py` precedent).
The brain and the hint bridge are `turn_fakes`' scripted ones, so every assertion here is
about the SERIES -- schedule, handshake, settlement, artifacts -- and never about strategy.

`LoopClient` is the whole trick: a `KitPeerClient`-shaped double whose four pushes land
directly in the other seat's `Inboxes`. That is exactly what the real client does across a
socket, so a pair of runners wired this way exercises the same code path a league run takes,
including the greeting exchange and the both-reveal-then-both-verify audit, in milliseconds.

The budgets are deliberately small and the clock is fake: `TickClock.rest` advances virtual
time instead of sleeping, so a timeout test costs nothing and a healthy run never waits.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

from pursuit.kit.client import PeerUnreachable
from pursuit.kit.deadlines import FakeClock
from pursuit.kit.kit_config_fields import KitBudgets
from pursuit.kit.negotiate import our_greeting
from pursuit.kit.outcome import Role
from pursuit.kit.scent import REFERENCE_MODEL
from pursuit.kit.series import SeriesRunner
from pursuit.kit.series_handshake import greeting_nonce
from pursuit.kit.series_seat import our_lock_hashes
from pursuit.kit.tools import Inboxes
from tests.unit.kit.turn_fakes import GAME_PARAMS, TERMS, FakeBrain, FakeHints

#: The lock families this peer declares, and the two ids a rehearsal sorts.
WIRE_SHAPE = "reference-v3"
INFO_MODE = "belief"
FIRST = "aaa-team"
SECOND = "zzz-team"
COMMIT = "b0b0000c0fc0fc0fc0fc0fc0fc0fc0fc0fc0f5c0"
LLM = "template-fallback (no LLM calls)"

#: Virtual seconds. Small on purpose: nothing here sleeps, and a budget that expires quickly
#: is what makes the silent-opponent path assertable without a 180-second test.
BUDGETS = KitBudgets(turn_timeout=10.0, watchdog_timeout=1.0, poll_interval=0.1,
                     connect_timeout=1.0, inbound_buffer_limit=4, audit_wait=10.0,
                     negotiation_wait=10.0)

CFG = SimpleNamespace(terms=TERMS, scent_model=REFERENCE_MODEL, wire_shape=WIRE_SHAPE,
                      info_mode=INFO_MODE, group_name="khm-mn17", budgets=BUDGETS,
                      members=())
AGENT_CFG = SimpleNamespace(params=GAME_PARAMS)

#: The four lock hashes both seats of a rehearsal declare -- identical, so nothing refuses.
LOCKS = our_lock_hashes(CFG)


def greeting(*, group: str = SECOND, opponent: str = FIRST, role: Role = Role.THIEF,
             n: int = 1) -> dict:
    """A well-formed greeting from one seat, signed over the terms both seats share."""
    return our_greeting(CFG, group_id=group, role=Role(role).value, sub_game_number=n,
                        nonce=greeting_nonce(n), locks=LOCKS, identity={"group_id": group},
                        opponent_group=opponent).to_wire()


class TickClock(FakeClock):
    """A `LoopClock`-shaped fake: `rest` advances virtual time AND yields to the loop.

    Both halves matter. Advancing is what lets a 180-second budget expire inside a test; the
    bare `await asyncio.sleep(0)` is what lets the OTHER seat's task run, and without it two
    runners gathered on one loop would spin in their own poll loops until both timed out.
    """

    async def rest(self, seconds: float) -> None:
        self.advance(seconds)
        await asyncio.sleep(0)


class LoopClient:
    """A `KitPeerClient` double: every push lands in the far seat's inboxes."""

    def __init__(self, url: str = "loopback://peer") -> None:
        self.url = url
        self.target: Inboxes | None = None
        self.sent: list[tuple[str, dict]] = []
        self.unreachable = False
        self.closed = False

    async def negotiate(self, msg: dict) -> dict:
        return self._put("agreements", msg)

    async def send_turn(self, msg: dict) -> dict:
        return self._put("turns", msg)

    async def send_audit(self, payload: dict) -> dict:
        return self._put("audits", payload)

    async def send_control(self, msg: dict) -> dict:
        return self._put("controls", msg)

    async def close(self) -> None:
        self.closed = True

    def _put(self, queue: str, message: dict) -> dict:
        """Deliver, or refuse exactly as an unreachable peer does."""
        self.sent.append((queue, dict(message)))
        if self.unreachable or self.target is None:
            raise PeerUnreachable(f"{queue} -> {self.url}: nobody is listening")
        getattr(self.target, queue).put_nowait(dict(message))
        return {"ok": True}


def factories(moves=(), barriers=None, text: str = "quiet by the docks"):
    """`(brain_factory, hint_factory)` handing out scripted doubles, fresh per sub-game."""
    def brain_factory(role, n):
        return FakeBrain(role, moves, barriers)

    def hint_factory(brain, n):
        return FakeHints(text)

    return brain_factory, hint_factory


def runner(tmp_path, *, role: Role, ours: str, theirs: str | None, client: LoopClient,
           inboxes: Inboxes, moves=(), barriers=None, num_games: int = 1,
           fixed_seat: bool = False, log=lambda line: None) -> SeriesRunner:
    """One seat, wired to doubles and to its own artifact subtree."""
    brain_factory, hint_factory = factories(moves, barriers)
    return SeriesRunner(
        cfg=CFG, agent_cfg=AGENT_CFG, our_group=ours, group_name=CFG.group_name,
        opponent_group=theirs, role_process=role, inboxes=inboxes, client=client,
        brain_factory=brain_factory, hint_factory=hint_factory, clock=TickClock(),
        artifact_root=tmp_path / ours, identity={"group_id": ours}, llm_model=LLM,
        num_games_declared=0, num_games=num_games, fixed_seat=fixed_seat,
        code_commit=COMMIT, log=log)


def pair(tmp_path, *, moves=(), barriers=None, num_games: int = 1, fixed_seat: bool = False):
    """A police seat and a thief seat, each dialling the other. `FIRST` is natural police."""
    boxes = {Role.POLICE: Inboxes(), Role.THIEF: Inboxes()}
    clients = {Role.POLICE: LoopClient(), Role.THIEF: LoopClient()}
    clients[Role.POLICE].target, clients[Role.THIEF].target = boxes[Role.THIEF], boxes[Role.POLICE]
    police = runner(tmp_path, role=Role.POLICE, ours=FIRST, theirs=SECOND,
                    client=clients[Role.POLICE], inboxes=boxes[Role.POLICE], moves=moves,
                    barriers=barriers, num_games=num_games, fixed_seat=fixed_seat)
    thief = runner(tmp_path, role=Role.THIEF, ours=SECOND, theirs=FIRST,
                   client=clients[Role.THIEF], inboxes=boxes[Role.THIEF],
                   num_games=num_games, fixed_seat=fixed_seat)
    return police, thief
