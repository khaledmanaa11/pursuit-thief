"""The four §7 handshake DECISIONS, and the public surface of the lock layer (kit SPEC §7).

Import everything lock-shaped from here: the doc envelope and the eight registrations live
in :mod:`pursuit.kit.locks_docs` / :mod:`pursuit.kit.locks_registry` only because of the
150-line rule, and are re-exported below.

ONE RULE, FOUR PLACES. ``lock_decision``, ``pairing_decision`` and
``uid_declaration_decision`` all say: *refuse only when BOTH peers declare and disagree;
omission never refuses, in either direction*. The unmodified reference peer declares
nothing at all, so a guard that fail-fasts on silence forfeits that game to itself -- a
self-inflicted technical loss (App. E rule 35 zeroes BOTH teams), not a safeguard. The two
later functions delegate to the first rather than restating it, so the three cannot drift.

``delivery_decision`` is the odd one out and deliberately so: transport tolerance, no rules
tolerance. A redelivered message absorbs; a SECOND, DIFFERENT commit for a step already
played is equivocation and stays loud.

Ported from the kit's ``verify_vectors.py`` (``ref_lock_decision``, ``ref_pairing_decision``,
``ref_uid_declaration_decision``, ``ref_delivery_decision``); every row of
``vectors/{locked_model,pairing_declaration,uid_declaration,delivery_contract}.json`` is
asserted in ``tests/unit/kit/test_locks.py``.
"""

from __future__ import annotations

from pursuit.kit.locks_docs import (
    BOOK_KERNEL_ROWS,
    LOCK_DOC_KEYS,
    LOCK_FAMILIES,
    lock_doc,
    lock_hash,
    scent_book_doc,
    scent_subtractive_doc,
    wire_bookletter_doc,
    wire_reference_doc,
)
from pursuit.kit.locks_registry import (
    binding_commit_grid_doc,
    binding_none_doc,
    doc_for,
    hash_for,
    info_belief_doc,
    info_exact_doc,
    our_locks,
    registered_names,
)
from pursuit.network.config_hash import digests_match

__all__ = (
    "BOOK_KERNEL_ROWS", "LOCK_DOC_KEYS", "LOCK_FAMILIES", "binding_commit_grid_doc",
    "binding_none_doc", "delivery_decision", "doc_for", "hash_for", "info_belief_doc",
    "info_exact_doc", "lock_decision", "lock_doc", "lock_hash", "our_locks",
    "pairing_decision", "registered_names", "scent_book_doc", "scent_subtractive_doc",
    "uid_declaration_decision", "wire_bookletter_doc", "wire_reference_doc",
)

PLAY = "play"
REFUSE = "refuse"


def lock_decision(ours: object, theirs: object) -> str:
    """``"play"`` or ``"refuse"`` on one family's declared hash.

    A value that is not a ``str`` counts as SILENCE, not as a mismatch. The kit's own uid
    rule spells out why -- refusing over a peer's representation choice turns a cosmetic
    wire difference into a lost game -- and it is also what keeps a peer-supplied non-string
    out of ``secrets.compare_digest``, where it would raise ``TypeError`` straight through
    the handshake and hand the opponent rule 36 against us.
    """
    if not isinstance(ours, str) or not isinstance(theirs, str):
        return PLAY
    return PLAY if digests_match(ours, theirs) else REFUSE


def pairing_decision(mine: dict, theirs: dict) -> str:
    """``"play"``, ``"refuse:sub_game"`` or ``"refuse:role"`` on the two pairing extras.

    *mine* / *theirs* are the declared negotiate extras -- ``{"sub_game_number": int,
    "role": str}``, either key possibly absent. Three rules, in the order they bite:

    1. **Sub-game mismatch refuses.** One game cannot carry two indices, and the side that
       failed a handshake runs AHEAD (a failed handshake ends in ~60s, a sub-game takes
       minutes) and never resynchronises.
    2. **Role collision refuses.** The two sides are complementary; two of the same side
       can only deadlock, and the deadlock costs a whole turn budget to discover.
    3. **Omission never refuses**, and a value of the wrong type is treated as silence.

    Raises ``TypeError`` naming the offending argument when either side is not a dict.
    """
    for name, value in (("mine", mine), ("theirs", theirs)):
        if not isinstance(value, dict):
            raise TypeError(f"pairing_decision {name} must be a dict, got {type(value).__name__}")
    mine_sg, theirs_sg = mine.get("sub_game_number"), theirs.get("sub_game_number")
    if _is_int(mine_sg) and _is_int(theirs_sg) and mine_sg != theirs_sg:
        return "refuse:sub_game"
    mine_role, theirs_role = mine.get("role"), theirs.get("role")
    if isinstance(mine_role, str) and isinstance(theirs_role, str) and mine_role == theirs_role:
        return "refuse:role"
    return PLAY


def _is_int(value: object) -> bool:
    """``bool`` is an ``int`` subclass; a declared ``True`` is not a sub-game number."""
    return isinstance(value, int) and not isinstance(value, bool)


def uid_declaration_decision(derived: object, declared: object) -> str:
    """Refuse only when both peers declare a derived ``game_uid`` and the values differ.

    *derived* is OURS (derived from the flat negotiated terms and the two sorted group
    ids), *declared* is the peer's. The uid never crosses the wire otherwise, so a peer
    that derived it from a WIDER object than the signed terms produces a uid that is
    deterministic, self-consistent across all four of its artifacts, and wrong only against
    us -- invisible until two reports are diffed, the morning after the games. Delegates to
    :func:`lock_decision` so the omission rule cannot drift between the two.
    """
    return lock_decision(derived, declared)


def delivery_decision(state: dict, arrival: dict) -> str:
    """What a receiver must do with one inbound turn message (at-least-once transport).

    ``state`` = ``{"played": {step: commit}, "window": int, "next": step}``;
    ``arrival`` = ``{"step": int, "commit": str}``. Returns one of:

    * ``"absorb"`` -- a redelivery of something already played, keyed on the COMMIT rather
      than on ``(kind, step)``: the commit is the one field a retry cannot vary, so keying
      on it collapses the retry while keeping a second, DIFFERENT commit distinguishable.
    * ``"equivocation"`` -- a different (or uncomparable) commit for a played step. Two
      commitments for one step is exactly what commit-reveal exists to catch.
    * ``"apply"`` -- the next expected step; apply it and drain anything buffered behind it.
    * ``"buffer"`` -- an out-of-order arrival inside the reorder window.
    * ``"discard"`` -- below ``next`` and never played: ``next`` only advances past accepted
      steps, so this can never become applicable and buffering it holds it forever.
    * ``"violation"`` -- past the window bound. The window IS the flood rule.

    Missing state/arrival keys raise ``KeyError`` naming the key -- a receiver that defaults
    them invents an ordering the sender never sealed.
    """
    played, step, commit = state["played"], arrival["step"], arrival["commit"]
    nxt, window = state["next"], state["window"]
    if str(step) in played or step in played:
        seen = played.get(str(step), played.get(step))
        matched = isinstance(seen, str) and isinstance(commit, str) and digests_match(seen, commit)
        return "absorb" if matched else "equivocation"
    if step == nxt:
        return "apply"
    if step < nxt:
        return "discard"
    return "buffer" if step - nxt <= window else "violation"
