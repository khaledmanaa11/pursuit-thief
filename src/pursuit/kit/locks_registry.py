"""The eight registered lock docs, indexed, plus the hashes THIS peer declares (kit SPEC §7).

Holds the two policy families (``info_mode``, ``smell_binding``); the two model families
live in :mod:`pursuit.kit.locks_docs`, which also owns the envelope. Split for the
150-line rule, not for a conceptual boundary -- import everything from
:mod:`pursuit.kit.locks`, which re-exports the whole surface.

Same preimage discipline as ``locks_docs``: every literal below is reproduced verbatim
from ``vectors/locked_model.json`` and pinned by that file's ``sha256`` fields, which
``tests/unit/kit/test_locks_registry.py`` asserts for all eight docs.
"""

from __future__ import annotations

from collections.abc import Callable

from pursuit.kit.canonical import canonical_hash
from pursuit.kit.locks_docs import (
    lock_doc,
    lock_hash,
    scent_book_doc,
    scent_subtractive_doc,
    wire_bookletter_doc,
    wire_reference_doc,
)

# Shared verbatim prose: `belief` and `exact` register the SAME enforcement and
# provability notes, so they are written once rather than twice-and-drifting.
_ENFORCEMENT = ("structural under wire_shape reference-v3 (the rival's position never crosses "
                "the wire); an honor term under bookletter-v3, where the wire carries it and "
                "only the brain's restraint withholds it")
_PROVABLE = {
    "mismatch": True,
    "violation": False,
    "why": "a mismatch is provable from the two negotiate records; a violation is not, because "
           "a decision record does not disclose which information produced it",
}
_OBSERVATION_NOTE = "the observation space the brain is entitled to read"


def info_belief_doc() -> dict:
    """``info_mode: belief`` -- PROMOTED, and the mode this peer plays."""
    return lock_doc("info_mode", "belief", {
        "rival_position_in_observation": False,
        "sources": ["own_state", "rival_scent", "hints"],
        "enforcement": _ENFORCEMENT,
        "artifact_provable": dict(_PROVABLE),
    }, {
        "note": _OBSERVATION_NOTE,
        "observation_keys": ["self", "barriers", "smell_grid", "hint"],
    })


def info_exact_doc() -> dict:
    """``info_mode: exact`` -- PROPOSED, registered as ``belief``'s counterpart."""
    return lock_doc("info_mode", "exact", {
        "rival_position_in_observation": True,
        "sources": ["own_state", "rival_position", "rival_scent", "hints"],
        "enforcement": _ENFORCEMENT,
        "artifact_provable": dict(_PROVABLE),
    }, {
        "note": _OBSERVATION_NOTE,
        "observation_keys": ["self", "barriers", "rival_position", "smell_grid", "hint"],
    })


def binding_none_doc() -> dict:
    """``smell_binding: none`` -- the unbound default, made SAYABLE rather than silent."""
    return lock_doc("smell_binding", "none", {}, {
        "note": "the default and the whole of today's wire: the transmitted grid is "
                "unauthenticated. Registered so that `unbound` is a state a peer can declare "
                "rather than a silence it cannot distinguish from ignorance.",
        "sealed_record_keys_added": [],
    })


def binding_commit_grid_doc() -> dict:
    """``smell_binding: commit_grid_v1`` -- PROPOSED; NOT declared, it moves a commit preimage."""
    grid = {"2,3": 0.9, "2,4": 0.6, "10,1": 0.3}
    return lock_doc("smell_binding", "commit_grid_v1", {
        "binds": "smell_grid", "sealed_record_key": "smell_grid_sha256",
        "digest": "sha256(canonical_json(smell_grid_as_transmitted))",
        "grid_as_transmitted": "the exact wire value of that step's smell_grid; an empty grid "
                               "is {} and hashes as {}",
        "commit_construction": "unchanged — the key rides the existing section-3 preimage",
        "wire": "unchanged", "verified_at": "mutual_audit", "mismatch_grade": "audit",
        "buys": ["authenticity"], "does_not_buy": ["privacy"],
    }, {
        "note": "the digest a sender seals for one step; the verifier re-hashes the grid it "
                "archived as received and compares",
        "smell_grid": dict(grid),
        "smell_grid_sha256": canonical_hash(grid),
        "empty_grid_sha256": canonical_hash({}),
    })


_BUILDERS: dict[tuple[str, str], Callable[[], dict]] = {
    ("scent_model", "subtractive_chebyshev_v1"): scent_subtractive_doc,
    ("scent_model", "multiplicative_book_v1"): scent_book_doc,
    ("wire_shape", "reference-v3"): wire_reference_doc,
    ("wire_shape", "bookletter-v3"): wire_bookletter_doc,
    ("info_mode", "belief"): info_belief_doc,
    ("info_mode", "exact"): info_exact_doc,
    ("smell_binding", "none"): binding_none_doc,
    ("smell_binding", "commit_grid_v1"): binding_commit_grid_doc,
}


def registered_names(family: str) -> tuple[str, ...]:
    """The model names registered under *family*, in registration order."""
    names = tuple(name for fam, name in _BUILDERS if fam == family)
    if not names:
        raise KeyError(f"no lock registrations for family {family!r}")
    return names


def doc_for(family: str, name: str) -> dict:
    """The registered doc for (*family*, *name*); ``KeyError`` naming both if unregistered."""
    try:
        builder = _BUILDERS[(family, name)]
    except KeyError:
        raise KeyError(f"no registered lock doc for family={family!r} name={name!r}") from None
    return builder()


def hash_for(family: str, name: str) -> str:
    """The value that crosses the wire for (*family*, *name*)."""
    return lock_hash(doc_for(family, name))


def our_locks(scent_model: str, wire_shape: str, info_mode: str, smell_binding: str) -> dict:
    """The four ``"<family>_sha256"`` extras THIS peer declares at negotiate.

    Every family is named explicitly -- there is no default -- because a silent default
    would declare a model we are not running, and both-declare-and-differ REFUSES. Raises
    ``KeyError`` naming the family and the unregistered name.
    """
    chosen = {"scent_model": scent_model, "wire_shape": wire_shape,
              "info_mode": info_mode, "smell_binding": smell_binding}
    return {f"{family}_sha256": hash_for(family, name) for family, name in chosen.items()}
