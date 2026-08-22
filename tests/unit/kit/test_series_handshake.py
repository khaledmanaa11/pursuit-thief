"""`kit/series_handshake.py` -- symmetric push, tolerated bystanders, and a bounded budget.

Two behaviours here are the kit's and cost a league window when they are re-decided: the two
pairing codes are TOLERATED (a bystander's greeting belongs to a different game, so we say so
and keep waiting on the same budget) and everything else raises at once. The third is ours: an
opponent whose port is not up yet is re-offered the greeting inside that same budget, never a
widened one.
"""

from __future__ import annotations

import pytest

from pursuit.kit.client import PeerUnreachable
from pursuit.kit.negotiate import Refused
from pursuit.kit.outcome import Role
from pursuit.kit.series_handshake import (
    greeting_group,
    greeting_nonce,
    handshake,
    learn_opponent,
)
from pursuit.kit.tools import Inboxes
from tests.unit.kit.series_fakes import (
    CFG,
    FIRST,
    LOCKS,
    SECOND,
    LoopClient,
    TickClock,
    greeting,
)


async def open_one(inboxes: Inboxes, client, *, n: int = 1, budget: float = 5.0, log=None):
    return await handshake(cfg=CFG, client=client, inboxes=inboxes, our_group=FIRST,
                           identity={"group_id": FIRST}, locks=LOCKS, role=Role.POLICE, n=n,
                           opponent_group=SECOND, budget=budget, interval=0.1,
                           clock=TickClock(), log=log or (lambda line: None))


def test_the_greeting_nonce_is_the_sub_game_number_in_32_hex_digits():
    assert greeting_nonce(3) == "0" * 31 + "3"
    with pytest.raises(TypeError):
        greeting_nonce("3")


def test_greeting_group_reads_the_id_from_either_place_and_never_raises():
    assert greeting_group({"group_id": SECOND}) == SECOND
    assert greeting_group({"identity": {"group_id": SECOND}}) == SECOND
    assert greeting_group({"identity": "not an object"}) is None
    assert greeting_group("not a greeting") is None


async def test_learn_opponent_reads_the_id_and_puts_the_greeting_back():
    inboxes = Inboxes()
    inboxes.agreements.put_nowait(greeting())
    named = await learn_opponent(inboxes, budget=5.0, interval=0.1, clock=TickClock())
    assert named == SECOND
    assert inboxes.agreements.qsize() == 1, "the handshake still has to verify that greeting"


async def test_learn_opponent_gives_up_when_nobody_greets():
    clock = TickClock()
    assert await learn_opponent(Inboxes(), budget=1.0, interval=0.5, clock=clock) is None
    assert clock.now() >= 1.0


async def test_a_matching_greeting_is_accepted_and_the_uid_is_derived():
    inboxes, client = Inboxes(), LoopClient()
    client.target = Inboxes()
    inboxes.agreements.put_nowait(greeting())
    agreed = await open_one(inboxes, client)
    assert agreed.opponent_group == SECOND and agreed.game_id == f"{FIRST}-vs-{SECOND}"
    assert client.sent[0][0] == "agreements", "we push our own greeting unprompted"


async def test_a_bystanders_sub_game_is_refused_on_the_record_and_we_keep_waiting():
    """SPAR-N06 is tolerated: identical signed terms, different game."""
    inboxes, client = Inboxes(), LoopClient()
    client.target = Inboxes()
    lines: list[str] = []
    inboxes.agreements.put_nowait(greeting(n=4))
    inboxes.agreements.put_nowait(greeting(n=1))
    agreed = await open_one(inboxes, client, log=lines.append)
    assert agreed.opponent_group == SECOND
    assert any("SPAR-N06" in line for line in lines)


async def test_a_role_collision_is_tolerated_too():
    inboxes, client = Inboxes(), LoopClient()
    client.target = Inboxes()
    lines: list[str] = []
    inboxes.agreements.put_nowait(greeting(role=Role.POLICE))
    inboxes.agreements.put_nowait(greeting())
    await open_one(inboxes, client, log=lines.append)
    assert any("SPAR-N07" in line for line in lines)


async def test_a_greeting_that_is_not_a_greeting_raises_at_once():
    inboxes, client = Inboxes(), LoopClient()
    client.target = Inboxes()
    inboxes.agreements.put_nowait({"terms": {"board_size": 7}})
    with pytest.raises(Refused) as caught:
        await open_one(inboxes, client)
    assert caught.value.code == "SPAR-N02"


async def test_an_exhausted_budget_refuses_with_the_code_that_names_a_missing_counterpart():
    inboxes, client = Inboxes(), LoopClient()
    client.target = Inboxes()
    with pytest.raises(Refused) as caught:
        await open_one(inboxes, client, budget=1.0)
    assert caught.value.code == "SPAR-N09"


async def test_a_peer_that_is_not_up_yet_is_re_offered_the_greeting_inside_one_budget():
    """The startup race is a two-second delay, not a lost window -- and the budget is the same."""
    inboxes, client = Inboxes(), LoopClient()
    lines: list[str] = []

    async def late(message: dict) -> dict:
        client.sent.append(("agreements", dict(message)))
        if len(client.sent) < 3:
            raise PeerUnreachable("the opponent has not bound its port yet")
        inboxes.agreements.put_nowait(greeting())
        return {"ok": True}

    client.negotiate = late
    agreed = await open_one(inboxes, client, log=lines.append)
    assert agreed.opponent_group == SECOND and len(client.sent) == 3
    assert any("re-offering" in line for line in lines)
