"""One sub-game's greeting exchange over a live wire -- symmetric push, then poll.

A port of the kit's `netplay.handshake` (fact sheet E section 2.1) onto our async transport.
Three things are the kit's and are copied rather than re-decided:

* **Nobody opens.** Both sides push their own greeting unprompted and then poll their OWN
  agreements queue; no reply is ever read, because every tool in this wire answers
  `{"ok": True}`. A design with an opener needs the pair to agree who it is, and that
  agreement is one more thing a perfect handshake can hide a disagreement about.
* **The handshake runs once per sub-game**, all six times, not once per series -- so a
  greeting that fails only the pairing check belongs to a DIFFERENT game and is refused on the
  record while we keep waiting inside the same budget (`SPAR-N06`/`SPAR-N07`, the two tolerated
  codes). Terms drift and a bad signature still raise at once.
* **The greeting nonce is the sub-game number in 32 hex digits.** It signs the terms, it is not
  a commitment, and the kit's own peer derives it exactly this way, so a nonce mismatch can
  never be the thing two conformant peers fall out over. Sealed MOVE nonces are `secrets`, and
  that is a different stream entirely (`kit/records.py`).

THE PUSH IS RETRIED INSIDE THE SAME BUDGET, NOT WIDENED. A peer whose port is not up yet is
the ordinary startup race, and `KitPeerClient` gives up on it long before our negotiation
budget does; re-offering the same greeting on a later lap costs nothing (an identical
greeting either verifies or is refused as a stale sub-game) and turns a lost league window
into a two-second delay. What it never does is extend the budget.
"""

from __future__ import annotations

from pursuit.kit.client import PeerUnreachable
from pursuit.kit.config import KitConfig
from pursuit.kit.negotiate import Agreed, Refused, our_greeting, verify_peer
from pursuit.kit.negotiate_greeting import require_sub_game
from pursuit.kit.negotiate_refusals import TOLERATED, budget_exhausted
from pursuit.kit.outcome import Role
from pursuit.kit.series_wire import take_queued
from pursuit.kit.tools import Inboxes

__all__ = ["greeting_group", "greeting_nonce", "handshake", "learn_opponent"]

IDENTITY = "identity"
GROUP_ID = "group_id"

REFUSED_LINE = "  refused a greeting: {refusal}"
UNREACHABLE_LINE = "  the opponent's negotiate is not answering yet ({detail}) -- re-offering"


def greeting_nonce(n: int) -> str:
    """The sub-game number in 32 hex digits, the kit's own `f"{n:032x}"`."""
    return f"{require_sub_game(n):032x}"


def greeting_group(raw: object) -> str | None:
    """The group id an inbound greeting names, top level or inside `identity`, or None.

    Deliberately total: a greeting we cannot read a group id out of is refused later by
    `verify_peer` with `SPAR-N08`, and this function exists only to learn who is on the other
    end before we can build a greeting of our own.
    """
    if not isinstance(raw, dict):
        return None
    identity = raw.get(IDENTITY)
    named = raw.get(GROUP_ID) or (
        identity.get(GROUP_ID) if isinstance(identity, dict) else None)
    return named if isinstance(named, str) and named else None


async def learn_opponent(inboxes: Inboxes, *, budget: float, interval: float, clock) -> str | None:
    """First contact: read the opponent's group id off a greeting and PUT IT BACK.

    Nothing is consumed. The schedule needs the id before we can know whether this sub-game is
    even ours, but the greeting itself still has to reach the handshake's own `verify_peer` --
    swallowing it here would make the first sub-game time out against a peer that greeted us
    correctly. Returns None when nobody greets inside the budget.
    """
    deadline = clock.now() + float(budget)
    while clock.now() < deadline:
        raw = take_queued(inboxes.agreements)
        if raw is not None:
            inboxes.agreements.put_nowait(raw)
            named = greeting_group(raw)
            if named:
                return named
        await clock.rest(interval)
    return None


async def _push(client, wire: dict, log) -> bool:
    """Offer our greeting once. False (never an exception) when the peer is not up yet."""
    try:
        await client.negotiate(wire)
    except PeerUnreachable as exc:
        log(UNREACHABLE_LINE.format(detail=type(exc).__name__))
        return False
    return True


async def handshake(*, cfg: KitConfig, client, inboxes: Inboxes, our_group: str, identity: dict,
                    locks: dict, role: Role | str, n: int, opponent_group: str | None,
                    budget: float, interval: float, clock, log=print) -> Agreed:
    """Exchange greetings for ONE sub-game, or refuse with a code an operator can grep.

    `opponent_group` is declared when known, which makes the greeting carry the derived
    `game_uid` (kit SPEC section 7.3); omission never refuses, so first contact declaring none
    is legal in both directions.

    Raises
    ------
    Refused
        `SPAR-N09` when the budget is exhausted, or the code of any refusal that is not one of
        the two tolerated pairing codes.
    """
    mine = our_greeting(cfg, group_id=our_group, role=Role(role).value, sub_game_number=n,
                        nonce=greeting_nonce(n), locks=locks, identity=identity,
                        opponent_group=opponent_group)
    wire = mine.to_wire()
    pushed = False
    last: Refused | None = None
    deadline = clock.now() + float(budget)
    while clock.now() < deadline:
        if not pushed:
            pushed = await _push(client, wire, log)
        raw = take_queued(inboxes.agreements)
        if raw is None:
            await clock.rest(interval)
            continue
        try:
            return verify_peer(our_group_id=our_group, ours=mine, raw=raw)
        except Refused as exc:
            last = exc
            log(REFUSED_LINE.format(refusal=exc))
            if exc.code not in TOLERATED:
                raise
    raise budget_exhausted(last.code if last is not None else None)
