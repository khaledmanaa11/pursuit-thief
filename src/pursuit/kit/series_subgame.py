"""One sub-game against a LIVE opponent: the step loop and the audit exchange.

A port of the kit's `netplay._play_one` / `_take_own_turn` / `_await_applied` (fact sheet E
sections 3 and 4) onto our async `SubGamePeer`. Four things are the kit's, and each one cost a
real team a league window:

* **THE THIEF MOVES FIRST.** The `wire_shape` lock does not cover turn order, so a peer that
  plays police-first sits through a perfect handshake and then times out while the other side
  does the same, each blaming the other -- the contradictory-reports shape rule 35 zeroes on
  BOTH teams. `reference-v3` inherits the reference's order and we play what we name.
* **One deadline per EXPECTED message, and nothing renews it.** A redelivery or a
  buffered-ahead arrival proves the opponent is alive but does not discharge what it owes us;
  letting it renew would also let us move again on stale state, seal a different record, and
  diverge from an honest peer because of the network.
* **The step ceiling binds BOTH roles.** Past `max_steps` we stop sealing and only wait: for
  the thief's claim, or for our own deadline to classify a silent opponent by rule.
* **A settled seat delivers what it still owes before it stops talking.** The opponent cannot
  see the board; walking away holding a concession or an answer makes it wait out its budget
  and settle a game it lost as a timeout nobody caused.

INBOUND RULE-BREAKAGE IS CLASSIFIED, NEVER CRASHED. An equivocation, a barrier from the thief
or an impossible move ends THIS sub-game as a technical loss; the series continues, because
abandoning the rest leaves the opponent playing a match we had quietly quit.
"""

from __future__ import annotations

from pursuit.kit.audit import AuditResult
from pursuit.kit.board import IllegalMove
from pursuit.kit.inbox import Equivocation, ProtocolViolation
from pursuit.kit.messages import WireRefusal, validate_audit
from pursuit.kit.outcome import Outcome, Role
from pursuit.kit.turn import SubGamePeer
from pursuit.kit.turn_terminal import verify_reveal

__all__ = ["Reveal", "await_applied", "await_reveal", "play_sub_game", "take_own_turn"]

#: Everything an inbound message can legitimately be refused for. Classified, not raised.
CLASSIFIED = (Equivocation, ProtocolViolation, IllegalMove, WireRefusal)

NO_TURN_EVER = (
    "  no turn was EVER exchanged after a successful handshake -- that pattern is almost never "
    "a dead peer, it is a TURN-ORDER disagreement: reference-v3 plays thief-first and a peer "
    "that plays police-first waits here forever while we do the same"
)
CLASSIFIED_LINE = "  technical loss -- {kind}: {detail}"


class Reveal:
    """The opponent's end-of-sub-game disclosure: our verdict on it, and their raw chain.

    The chain is kept because the log artifact carries BOTH sealed chains -- a log with only
    our own half is half a file, and a verifier re-hashes both. `SubGamePeer.verify_audit_if_ready`
    answers the verdict alone, which is why this module polls the reveal itself.
    """

    def __init__(self, result: AuditResult | None = None,
                 records: list[dict] | None = None) -> None:
        self.result = result
        self.records: list[dict] = list(records or [])

    @property
    def present(self) -> bool:
        """True when a reveal arrived and was auditable at all."""
        return self.result is not None and not self.result.skipped

    @property
    def passed(self) -> bool:
        """True only when a reveal arrived AND re-hashed clean under our own serializer."""
        return self.present and bool(self.result.passed)


async def take_own_turn(peer: SubGamePeer) -> Outcome | None:
    """Take and push our half-turn; an Outcome when OUR OWN move ended the sub-game.

    The self-checks are the THIEF's and they follow the thief's move wherever it sits in the
    round: a self-capture concedes with a terminal message, and reaching the survival threshold
    returns on the claim that already rode out on the message just sent.
    """
    if peer.step >= peer.terms.max_steps:
        return None
    await peer.transport.send_turn((await peer.take_turn()).to_wire())
    if peer.role is not Role.THIEF:
        return None
    own = peer.engine.self_captured()
    if own is not None:
        await _deliver_final(peer)
        return own
    return Outcome.SURVIVAL if peer.engine.survived() else None


async def _deliver_final(peer: SubGamePeer) -> None:
    """Push the last sealed record we owe, if we owe one."""
    final = await peer.terminal_message()
    if final is not None:
        await peer.transport.send_turn(final.to_wire())


async def await_applied(peer: SubGamePeer, *, budgets, clock) -> list | None:
    """Wait for the message we are OWED. None means our own deadline ran out."""
    peer.deadline.expect(f"turn {peer.inbox.next_step}", budgets.turn_timeout)
    while True:
        raw = peer.transport.poll_turn()
        if raw is not None:
            applied = peer.receive(raw)
            if applied:
                peer.deadline.clear()
                return applied
        if peer.deadline.expired():
            return None
        await clock.rest(budgets.poll_interval)


async def _read_batch(peer: SubGamePeer, applied: list) -> Outcome | None:
    """Answer and adjudicate the WHOLE drained batch, then decode the last hint."""
    verdict = None
    for message in applied:
        verdict = verdict or peer.adjudicate(message, peer.answer(message))
    await peer.decode_last_hint()
    return verdict


async def play_sub_game(peer: SubGamePeer, *, budgets, clock, log=print) -> Outcome:
    """Play our side of one sub-game to an outcome. Never raises for the opponent's bytes."""
    thief_first = peer.role is Role.THIEF
    saw_a_turn = False
    try:
        for _ in range(peer.terms.max_steps * 2):
            if thief_first:
                own = await take_own_turn(peer)
                if own is not None:
                    return own
            applied = await await_applied(peer, budgets=budgets, clock=clock)
            if applied is None:
                if not saw_a_turn:
                    log(NO_TURN_EVER)
                return Outcome.TIMEOUT
            saw_a_turn = True
            verdict = await _read_batch(peer, applied)
            if verdict is not None:
                await _deliver_final(peer)
                return verdict
            if not thief_first:
                own = await take_own_turn(peer)
                if own is not None:
                    return own
    except CLASSIFIED as exc:
        log(CLASSIFIED_LINE.format(kind=type(exc).__name__, detail=exc))
        return peer.fail(str(exc))
    return Outcome.SURVIVAL


def _audit(peer: SubGamePeer, raw: dict) -> Reveal:
    """Re-hash one arrived reveal with OUR serializer, all four layers armed."""
    result = verify_reveal(raw, peer.engine, peer.terms, played=peer.inbox.played,
                           concession=peer.settled.conceded,
                           answered_at=peer.settled.answered_at)
    return Reveal(result, validate_audit(raw).records)


async def await_reveal(peer: SubGamePeer, *, budgets, clock, log=print) -> Reveal:
    """Poll for the opponent's reveal and audit it. An empty `Reveal` means it never came.

    Both sides must have revealed before either can verify: whoever polls first against an
    inbox the other has not written to yet records a skipped audit, which reads from the
    artifacts exactly like a peer whose opponent went silent. A reveal that is not an audit
    payload at all is refused on shape and recorded as no reveal -- never crashed, because a
    malformed disclosure is the opponent's failure and our own settlement still has to happen.
    """
    deadline = clock.now() + budgets.audit_timeout
    while clock.now() < deadline:
        raw = peer.transport.poll_audit()
        if raw is not None:
            try:
                return _audit(peer, raw)
            except WireRefusal as exc:
                log(CLASSIFIED_LINE.format(kind=type(exc).__name__, detail=exc))
                return Reveal()
        await clock.rest(budgets.poll_interval)
    return Reveal()
