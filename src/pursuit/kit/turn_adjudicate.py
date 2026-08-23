"""Reading one inbound half-turn, and the adjudication switch it feeds.

Split from `turn.py` at the Segal Table 5 150-code-line ceiling. Both halves are pure
functions of the state handed to them, which is what makes each terminal condition testable
without a transport.

WHAT THE COP IS ENTITLED TO KNOW IS ALMOST NOTHING. Under hidden positions every terminal
condition reaches the cop as something the thief SAID -- an answered capture claim, or a
survival claim. The thief sees rules 46 and 47 directly, because those are facts about its own
cell. :func:`adjudicate` therefore reads `engine.self_captured()` first and the wire second,
and the priority order below is the kit's own, verbatim.

A `caught: true` ARRIVES IN TWO SHAPES AND THEY AUDIT DIFFERENTLY (fact sheet D §3.5). One
that echoes the cell we claimed is an ANSWER -- the co-location shape; one naming any other
cell is a CONCESSION -- a rule-46/47 ending only the thief could see. Both settle CAPTURE
immediately and both are carried out of here on the :class:`Settlement`, because both pay: a
false concession is worth five points over the zeroed row it replaces, and a false answer pays
the thief five AND us twenty, so neither peer can be left to catch it.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from pursuit.kit.engine import SubGameEngine
from pursuit.kit.inbox import Inbox, ProtocolViolation
from pursuit.kit.messages import TurnMessage, validate_turn
from pursuit.kit.outcome import Outcome, Role

_log = logging.getLogger(__name__)

#: Wire key names inside `claim_response` / `win_claim` -- structural, not values.
CAUGHT = "caught"
CLAIM = "claim"
TYPE = "type"
SURVIVAL = "survival"


def apply_inbound(inbox: Inbox, engine: SubGameEngine, raw: dict, *, hint_max_words: int,
                  cap_noted: bool) -> tuple[list[TurnMessage], bool]:
    """Offer one arrival to the receiver contract and apply whatever became ready.

    Returns `(messages applied in step order, the refreshed hint-cap-noted flag)`. An empty
    list is never an error -- the arrival was absorbed as a duplicate or buffered ahead of a
    gap. Real trouble raises: `WireRefusal` on shape, `Equivocation` on two commits for one
    step, `ProtocolViolation` past the reorder window or for a barrier from the thief.

    Only the cop places barriers (book ch.3), so a thief-sent one is refused loudly rather
    than absorbed: entering our physics it would corrupt a board both sides must agree on.
    The hint cap is the SENDER's rule, so an over-long hint is recorded once per sub-game as
    evidence and never enforced -- ending an honest game over prose costs us the game too.
    """
    applied: list[TurnMessage] = []
    for message in inbox.offer(raw):
        msg = validate_turn(message)
        if msg.barrier_placed is not None and msg.sender != Role.POLICE.value:
            raise ProtocolViolation(
                f"a barrier arrived from sender {msg.sender!r} -- only the cop places "
                f"barriers, so this message is not a legal turn of either role")
        engine.observe_barrier(msg.barrier_placed)
        engine.observe_scent(msg.smell_grid)
        observe_claim(engine, msg.capture_claim)
        words = len(msg.hint.split()) if msg.hint else 0
        if words > hint_max_words and not cap_noted:
            cap_noted = True
            _log.warning("kit turn: opponent hint is %d words against the signed cap of %d "
                         "-- recorded, not enforced; the cap is the sender's rule", words,
                         hint_max_words)
        applied.append(msg)
    return applied, cap_noted


def observe_claim(engine: SubGameEngine, claim: list | None) -> None:
    """Remember the cell the cop last claimed, for the brain bridge's Regime-A read.

    On the reference wire the claim is the cop's OWN current cell on every police turn (fact
    sheet D §3.2), so it is the one piece of rival position the wire hands the thief for
    free. It is evidence, not physics: a claim off the board is logged and ignored rather
    than refused, because answering it honestly (`caught: false`) already costs nothing and
    ending the sub-game over it would be a technical loss the opponent could dispute.
    """
    if claim is None:
        return
    cell = (int(claim[0]), int(claim[1]))
    if not engine.board.in_bounds(cell):
        _log.warning("kit turn: capture claim %s is off the board -- ignored", list(claim))
        return
    engine.rival_claim = cell


@dataclass
class Settlement:
    """One adjudication's verdict, plus what the audit must later corroborate."""

    outcome: Outcome | None = None
    #: A rule-46/47 `caught: true` naming a cell we never claimed (police seat only).
    conceded: dict | None = None
    #: The cell of an ANSWERED capture we settled on (police seat only).
    answered_at: list | None = None


def _caught(response: object) -> bool:
    """True for a `{"caught": true, ...}` object, and for nothing else."""
    return isinstance(response, dict) and bool(response.get(CAUGHT))


def adjudicate(engine: SubGameEngine, role: Role | str, incoming: TurnMessage,
               answer: dict | None, *, last_claim: list | None, step: int,
               max_steps: int) -> Settlement:
    """Decide only from what this seat is entitled to know. `Settlement()` means "play on".

    Priority is the kit's, and the order is load-bearing: our own capture, then our own
    truthful `caught` answer, then their `caught: true`, then their survival claim, then our
    own survival, then a thief sitting at the step ceiling.

    Raises ValueError for a role that is not a seat.
    """
    seat = Role(role)
    self_caught = engine.self_captured()
    if self_caught is not None:
        return Settlement(self_caught)
    if _caught(answer):
        return Settlement(Outcome.CAPTURE)
    if _caught(incoming.claim_response):
        return _their_caught(incoming.claim_response, seat, last_claim)
    if incoming.win_claim and incoming.win_claim.get(TYPE) == SURVIVAL:
        return Settlement(Outcome.SURVIVAL)
    if engine.survived():
        return Settlement(Outcome.SURVIVAL)
    if step >= max_steps and seat is Role.THIEF:
        return Settlement(Outcome.SURVIVAL)
    return Settlement()


def _their_caught(response: dict, seat: Role, last_claim: list | None) -> Settlement:
    """Classify a thief-sent `caught: true` as an ANSWER or a CONCESSION (fact sheet D §3.5).

    Only the police seat classifies: it is the only one that made a claim to compare against.
    Both shapes settle CAPTURE here and differ only in what the audit is armed with.
    """
    if seat is not Role.POLICE:
        return Settlement(Outcome.CAPTURE)
    if response.get(CLAIM) != last_claim:
        return Settlement(Outcome.CAPTURE, conceded=dict(response))
    return Settlement(Outcome.CAPTURE, answered_at=list(last_claim or []))
