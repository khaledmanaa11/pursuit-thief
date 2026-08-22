"""The pre-game gate of `wire_shape: reference-v3`: what we accept, and how a refusal travels.

A port of the league kit's `sparring/negotiate.py`, keeping the two things a re-write is
free to get wrong and an opponent can never tell us about:

1. **The decision ORDER.** N00 shape, N01 terms absent, N02 terms unusable, N03 terms
   differ, N04 signature, N05 locks, N06/N07 pairing, N08 group id, N10 uid. The order is
   the diagnosis: checking the signature before the terms diff reports "bad signature" for
   a `setting` typo, and the other team spends the afternoon auditing its hashing.
2. **Omission never refuses.** The locked-model, pairing and uid comparisons refuse only
   when BOTH peers declared and disagree -- the rule lives once, in `kit/locks.py`, and
   this module only asks. A guard that fail-fasts on a silent peer forfeits a game the
   unmodified reference peer would have played (App. E rule 35 zeroes BOTH teams).

`game_id` and `game_uid` are DERIVED here and never accepted as authority: a declared uid
is compared against our own derivation and is otherwise ignored (kit SPEC section 7.3).

The outbound half (`build_identity`, `our_greeting`) is in `negotiate_greeting.py` for the
150-line rule and is re-exported below, so callers keep one import path.

Two hardenings over the kit, both because this side faces a stranger's bytes rather than a
fixture: peer-supplied `nonce`/`signature`/`group_id` are type-checked before they reach
`terms_signature`/`game_uid` (the kit tests truthiness, and a JSON `123` nonce would raise
`TypeError` straight through the handshake -- our crash, their rule-36 win); and hex
comparison goes through `digests_match`, never `==` (CLAUDE.md).
"""

from __future__ import annotations

from dataclasses import dataclass

from pursuit.kit import negotiate_refusals as refusals
from pursuit.kit.canonical import game_id, game_uid, terms_signature
from pursuit.kit.config import TERMS_KEYS
from pursuit.kit.locks import REFUSE, lock_decision, pairing_decision, uid_declaration_decision
from pursuit.kit.messages import ControlMessage, Negotiation
from pursuit.kit.negotiate_greeting import (
    LOCK_SUFFIX,
    LOCK_WIRE_KEYS,
    REPO_SLOTS,
    build_identity,
    declared_locks,
    our_greeting,
    require_sub_game,
    require_text,
)
from pursuit.kit.negotiate_refusals import Refused
from pursuit.kit.outcome import Role
from pursuit.network.config_hash import digests_match

__all__ = ("LOCK_WIRE_KEYS", "REPO_SLOTS", "Agreed", "Refused", "build_identity",
           "declared_locks", "our_greeting", "refusal_control", "verify_peer")

#: The two pairing extras, and `pairing_decision`'s two refusing verdicts.
PAIRING_KEYS = ("sub_game_number", "role")
REFUSE_SUB_GAME = "refuse:sub_game"
REFUSE_ROLE = "refuse:role"
#: `ControlMessage.kind` for a refusal we keep waiting through, and one that ends us.
KIND_STATUS = "status"
KIND_QUIT = "quit"


@dataclass(frozen=True)
class Agreed:
    """What one accepted greeting establishes. Frozen: nothing re-decides it later."""

    game_id: str
    game_uid: str
    opponent_group: str
    opponent_role: str | None
    terms: dict


def _agreed_terms(ours: Negotiation, raw: dict) -> dict:
    """N01/N02/N03 -- the constitution, in the kit's order."""
    terms = raw.get("terms")
    if terms is None:
        raise refusals.no_terms(raw)
    if not isinstance(terms, dict):
        raise refusals.terms_not_object(terms)
    missing = sorted(set(TERMS_KEYS) - set(terms))
    if missing:
        raise refusals.terms_incomplete(missing)
    if terms != ours.terms:
        raise refusals.terms_differ(ours.terms, terms)
    return terms


def _check_signature(terms: dict, raw: dict) -> None:
    """N04 -- the signer's own nonce over the terms we received."""
    nonce, signature = raw.get("nonce"), raw.get("signature")
    if not (isinstance(nonce, str) and nonce and isinstance(signature, str) and signature):
        raise refusals.no_signature_pair()
    if not digests_match(terms_signature(terms, nonce), signature):
        raise refusals.signature_mismatch()


def _check_locks(ours: Negotiation, raw: dict) -> None:
    """N05 -- refuse only where both peers declared a family and the hashes differ."""
    for key in LOCK_WIRE_KEYS:
        mine = getattr(ours, key)
        if lock_decision(mine, raw.get(key)) == REFUSE:
            raise refusals.lock_mismatch(key.removesuffix(LOCK_SUFFIX), mine, raw.get(key))


def _check_pairing(ours: Negotiation, raw: dict) -> None:
    """N06/N07 -- same game, complementary seats."""
    mine = {key: value for key, value in
            (("sub_game_number", ours.sub_game_number), ("role", ours.role))
            if value is not None}
    theirs = {key: raw[key] for key in PAIRING_KEYS if key in raw}
    decision = pairing_decision(mine, theirs)
    if decision == REFUSE_SUB_GAME:
        raise refusals.sub_game_mismatch(ours.sub_game_number, theirs.get("sub_game_number"))
    if decision == REFUSE_ROLE:
        raise refusals.role_collision(ours.role)


def _opponent_group(raw: dict) -> str:
    """N08 -- the id we sort against, top level or inside `identity`."""
    identity = raw.get("identity")
    named = raw.get("group_id") or (
        identity.get("group_id") if isinstance(identity, dict) else None)
    if not isinstance(named, str) or not named:
        raise refusals.no_group_id()
    return named


def verify_peer(*, our_group_id: str, ours: Negotiation, raw: dict) -> Agreed:
    """Accept an inbound greeting as an `Agreed`, or refuse it with a diagnosis.

    *our_group_id* is passed explicitly and must equal the id we signed with: deriving the
    uid from a different id than the greeting declared is exactly the wrong-input failure
    of kit WARNINGS section 2 -- deterministic, self-consistent locally, wrong only against
    the opponent. That disagreement raises `ValueError`, because it is our bug and no
    refusal code describes it.

    Raises
    ------
    Refused
        With one of `SPAR-N00`..`SPAR-N08`, `SPAR-N10`; `.code` is stable and greppable.
    """
    require_text("our_group_id", our_group_id)
    if ours.group_id != our_group_id:
        raise ValueError(f"our_group_id {our_group_id!r} is not the id we signed with "
                         f"({ours.group_id!r}); the derived game_uid would be wrong only "
                         f"cross-team")
    if not isinstance(raw, dict):
        raise refusals.not_an_object(raw)
    terms = _agreed_terms(ours, raw)
    _check_signature(terms, raw)
    _check_locks(ours, raw)
    _check_pairing(ours, raw)
    opponent = _opponent_group(raw)
    derived = game_uid(terms, our_group_id, opponent)
    if uid_declaration_decision(derived, raw.get("game_uid")) == REFUSE:
        raise refusals.uid_mismatch(derived, raw.get("game_uid"))
    their_role = raw.get("role")
    return Agreed(game_id=game_id(our_group_id, opponent), game_uid=derived,
                  opponent_group=opponent,
                  opponent_role=their_role if isinstance(their_role, str) else None,
                  terms=terms)


def refusal_control(refused: Refused, *, sender: str, sub_game_number: int) -> ControlMessage:
    """Push a refusal back as a control message -- the only way one can travel.

    Every tool in this shape answers `{"ok": True}`, so a refusal cannot be a return value;
    the kit's own peer therefore never tells the other side why it left, and two teams burn
    a league window discovering it. `kind` is `status` for a TOLERATED code (we are still
    waiting inside the same budget) and `quit` for one that ends the series, so the receiver
    can tell "you are not my counterpart" from "we are done".
    """
    if not isinstance(refused, Refused):
        raise TypeError(f"refused must be a Refused, got {type(refused).__name__}")
    return ControlMessage(
        kind=KIND_STATUS if refused.code in refusals.TOLERATED else KIND_QUIT,
        sender=Role(sender).value, sub_game_number=require_sub_game(sub_game_number),
        status=refused.code, payload={"code": refused.code, "message": refused.message})
