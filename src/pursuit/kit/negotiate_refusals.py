"""SPAR-N00..N10 -- the refusal vocabulary of the `reference-v3` handshake, and its texts.

Ported from the league kit's `sparring/negotiate.py`. The codes are STABLE and greppable
on purpose: on league day an operator pastes one into a chat window and the other team
learns whose side the fix is on. The distinction the kit records losing two hours to, and
the reason these are eleven codes rather than one "handshake failed":

* `SPAR-N01` -- terms ABSENT. A differently-shaped greeting arriving under a reference
  wire: a wire-shape fault on the SENDER's side.
* `SPAR-N03` -- terms DIFFERING. Both peers speak this wire and their constitutions
  disagree: a config fault, and the diff names the key.

`SPAR-N06` and `SPAR-N07` are the only TOLERATED codes. A bystander team's greeting carries
identical signed terms and fails only the pairing check -- it belongs to a different game --
so the receiver says so on the record and keeps waiting inside the same budget. Every other
code aborts the series at once: terms drift and a bad signature are never a bystander.

`SPAR-N09` is the one code no inbound greeting produces; the handshake loop raises it when
its budget runs out, so it is defined here with the rest of the vocabulary.

Every builder RETURNS its exception instead of raising, so `negotiate.verify_peer` reads as
one straight list of `raise ...` lines in the kit's decision order.
"""

from __future__ import annotations

from pursuit.kit.canonical import canonical_str

NOT_AN_OBJECT = "SPAR-N00"
NO_TERMS = "SPAR-N01"
TERMS_SHAPE = "SPAR-N02"
TERMS_DIFFER = "SPAR-N03"
SIGNATURE = "SPAR-N04"
LOCK_MISMATCH = "SPAR-N05"
SUB_GAME_MISMATCH = "SPAR-N06"
ROLE_COLLISION = "SPAR-N07"
NO_GROUP_ID = "SPAR-N08"
BUDGET_EXHAUSTED = "SPAR-N09"
UID_MISMATCH = "SPAR-N10"

#: The eleven codes in decision order -- the order `verify_peer` can raise them in.
CODES = (NOT_AN_OBJECT, NO_TERMS, TERMS_SHAPE, TERMS_DIFFER, SIGNATURE, LOCK_MISMATCH,
         SUB_GAME_MISMATCH, ROLE_COLLISION, NO_GROUP_ID, BUDGET_EXHAUSTED, UID_MISMATCH)

#: Refusals a waiting peer absorbs and keeps polling through (see the module docstring).
TOLERATED = (SUB_GAME_MISMATCH, ROLE_COLLISION)


class Refused(Exception):  # noqa: N818 -- name fixed by the KIT-CONTRACTS §3 NEG contract
    """A handshake refusal carrying a stable code an operator can grep for."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


def _canon(obj: object) -> str:
    """Canonical text of *obj*, or its repr when it is not JSON-serialisable.

    A refusal builder that raises `TypeError` on a hostile greeting turns a clean,
    codified refusal into an unhandled crash -- which is the opponent's rule-36 win,
    not ours. The diagnosis degrades; it never explodes.
    """
    try:
        return canonical_str(obj)
    except TypeError:
        return repr(obj)


def not_an_object(raw: object) -> Refused:
    """N00 -- the greeting is not a JSON object at all."""
    return Refused(NOT_AN_OBJECT, f"greeting is {type(raw).__name__}, not an object")


def no_terms(raw: dict) -> Refused:
    """N01 -- no `terms` key: a wire-shape fault on the sender's side."""
    return Refused(
        NO_TERMS,
        "opponent greeting carries no `terms` at all. That is a differently-shaped greeting "
        "arriving under a reference wire -- a wire-shape fault on the sender's side, not a "
        "constitution disagreement. This wire expects flat terms + nonce + signature "
        f"(kit SPEC section 4). Keys we did get: {sorted(raw)}")


def terms_not_object(terms: object) -> Refused:
    """N02 -- `terms` is present but is not an object."""
    return Refused(TERMS_SHAPE, f"`terms` is {type(terms).__name__}, not an object")


def terms_incomplete(missing: list) -> Refused:
    """N02 -- `terms` is an object but is not the closed signed set."""
    return Refused(TERMS_SHAPE, f"opponent terms are incomplete; missing {missing}")


def terms_differ(ours: dict, theirs: dict) -> Refused:
    """N03 -- both peers speak this wire and their constitutions disagree."""
    diff = [f"{key}: ours={ours.get(key)!r} theirs={theirs.get(key)!r}"
            for key in sorted(set(ours) | set(theirs)) if ours.get(key) != theirs.get(key)]
    return Refused(
        TERMS_DIFFER,
        "opponent terms do not value-equal ours -- a constitution disagreement, not a wire "
        "fault.\n    " + "\n    ".join(diff) +
        "\n    If the values look identical, compare the canonical strings rather than the "
        "values: a float that differs only in repr is invisible in a diff and fatal to the "
        f"signature.\n    ours  : {_canon(ours)}\n    theirs: {_canon(theirs)}")


def no_signature_pair() -> Refused:
    """N04 -- nothing to verify: the nonce/signature pair is absent or untyped."""
    return Refused(SIGNATURE,
                   "greeting carries no usable nonce/signature pair of strings to verify")


def signature_mismatch() -> Refused:
    """N04 -- the terms matched, so the difference is in the serialization."""
    return Refused(
        SIGNATURE,
        "the terms signature does not verify. Since the terms themselves matched, the "
        "difference is in the serialization -- check `ensure_ascii=False` and the compact "
        "separators (kit SPEC section 2), the two places a clean-room port silently diverges.")


def lock_mismatch(family: str, ours: object, theirs: object) -> Refused:
    """N05 -- both peers declared this family and the doc hashes differ."""
    return Refused(
        LOCK_MISMATCH,
        f"{family} lock mismatch: we declared {ours}, they declared {theirs}. Both peers "
        f"declared and the hashes differ, so this is a real disagreement about the model -- "
        f"not a missing declaration.")


def sub_game_mismatch(ours: object, theirs: object) -> Refused:
    """N06 -- tolerated: this greeting belongs to a different game."""
    return Refused(
        SUB_GAME_MISMATCH,
        f"sub-game mismatch: we are playing sub-game {ours}, they declared {theirs}. One "
        f"game cannot carry two indices -- and the side that fails a handshake runs ahead, "
        f"because a failed handshake ends in seconds while a real sub-game takes minutes.")


def role_collision(role: object) -> Refused:
    """N07 -- tolerated: two of the same side can only deadlock."""
    return Refused(
        ROLE_COLLISION,
        f"role collision: both peers declared {role!r}. The two sides of a game are "
        f"complementary; two of the same side can only deadlock. Restart exactly one side "
        f"in the other seat.")


def no_group_id() -> Refused:
    """N08 -- no id to sort, so neither `game_id` nor `game_uid` can be derived."""
    return Refused(NO_GROUP_ID,
                   "greeting names no group_id (top level or identity), so no game_id can "
                   "be derived and no artifact set can be joined to the opponent's")


def budget_exhausted(last_code: str | None = None) -> Refused:
    """N09 -- raised by the handshake loop, never by an inbound greeting."""
    tail = f" (last refusal {last_code})" if last_code else ""
    return Refused(BUDGET_EXHAUSTED,
                   f"handshake budget exhausted; our counterpart never arrived{tail}")


def uid_mismatch(derived: str, declared: object) -> Refused:
    """N10 -- the last moment a wrong-input uid can surface before the reports are diffed."""
    return Refused(
        UID_MISMATCH,
        f"game_uid mismatch: we derive {derived} from the flat negotiated terms and the "
        f"sorted group ids; they declared {declared}. The terms already value-equal, so "
        f"their uid almost certainly came from a WIDER input than the extracted flat terms "
        f"-- deterministic, self-consistent across all four of their artifacts, and wrong "
        f"only cross-team (kit WARNINGS section 2). Check the input to their derive step, "
        f"not the derivation.")
