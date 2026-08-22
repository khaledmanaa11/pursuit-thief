"""The locked-model doc ENVELOPE and the two model-family registrations (kit SPEC §7).

A peer that wants to bind a modelling choice publishes a *doc*, hashes it, and declares
only the hash at negotiate time under ``"<family>_sha256"``. The doc itself never crosses
the wire, so the schema exists purely to make two teams' hashes COMPARABLE: two correct
implementations of the same model that serialize different field sets would refuse each
other for no reason at all.

WHY THESE LITERALS ARE NOT "INVENTED NUMBERS" (CLAUDE.md rule 1). Every value below is a
HASH PREIMAGE byte, not a game parameter: it is reproduced verbatim from the kit's own
registration in ``vectors/locked_model.json`` (mirrored at
``tests/unit/kit/vectors/locked_model.json``) and is pinned by that file's ``sha256``
field, which ``tests/unit/kit/test_locks_registry.py`` asserts for all eight docs. Change
one character here and the test fails, because the wire hash moves. The *playing* numbers
live in ``config/<role>/kit.json`` and are loaded by ``pursuit.kit.config``; nothing here
is read by the engine.

Source: kit ``verify_vectors.py`` (``LOCK_FAMILIES``, ``LOCK_DOC_KEYS``, ``ref_lock_doc``,
``ref_lock_hash``, ``ref_smell_emit``) and ``sparring/identity.py``.
"""

from __future__ import annotations

from pursuit.kit.canonical import canonical_hash

# The four families a peer may lock. Structural tokens (wire key stems), not measurements.
LOCK_FAMILIES = ("scent_model", "wire_shape", "info_mode", "smell_binding")
# The doc's CLOSED key set: params/example carry everything model-specific, so the
# envelope stays identical across families and versions.
LOCK_DOC_KEYS = ("family", "name", "params", "example")


def lock_doc(family: str, name: str, params: dict, example: dict) -> dict:
    """Build a §7 lock doc: exactly the four :data:`LOCK_DOC_KEYS`.

    Raises ``ValueError`` naming *family* when it is not one of :data:`LOCK_FAMILIES`.
    """
    if family not in LOCK_FAMILIES:
        raise ValueError(f"unknown family {family!r}; expected one of {LOCK_FAMILIES}")
    return {"family": family, "name": name, "params": params, "example": example}


def lock_hash(doc: dict) -> str:
    """The declared value: SHA-256 over the compact canonical doc (kit §2).

    Reuses ``pursuit.kit.canonical.canonical_hash`` so the repo keeps exactly ONE
    canonicalisation. Raises ``ValueError`` when *doc* does not carry exactly
    :data:`LOCK_DOC_KEYS` -- an unvalidated doc would hash to a value no opponent can
    reproduce, which reads on the wire as a lock mismatch rather than as our own bug.
    """
    if tuple(sorted(doc)) != tuple(sorted(LOCK_DOC_KEYS)):
        raise ValueError(f"lock doc must have exactly {LOCK_DOC_KEYS}, got {tuple(sorted(doc))}")
    return canonical_hash(doc)


def _emit_field(center: list[int], intensity: float, grid_size: int, board_size: int) -> dict:
    """The reference radial emission, needed only to build the scent doc's ``example``.

    A deliberate, documented duplicate of ``pursuit.kit.scent``'s emitter: this module is
    a WAVE-1 leaf and must not import a sibling wave-1 module, and the doc's example is a
    hash preimage that has to be reproduced here byte-for-byte regardless.
    """
    half = grid_size // 2
    falloff = intensity / (half + 1)
    out: dict[str, float] = {}
    for dr in range(-half, half + 1):
        for dc in range(-half, half + 1):
            r, c = center[0] + dr, center[1] + dc
            value = round(max(0.0, intensity - falloff * max(abs(dr), abs(dc))), 3)
            if 0 <= r < board_size and 0 <= c < board_size and value > 0.0:
                out[f"{r},{c}"] = value
    return out


def scent_subtractive_doc() -> dict:
    """``scent_model: subtractive_chebyshev_v1`` -- CORE, the reference model."""
    field = _emit_field([3, 3], 0.9, 5, 7)
    return lock_doc("scent_model", "subtractive_chebyshev_v1", {
        "field_size": 5, "emit_intensity": 0.9, "min_center_intensity": 0.5,
        "distance": "chebyshev", "falloff": "linear",
        "falloff_step": "emit_intensity / (field_size // 2 + 1)",
        "decay": "subtractive", "decay_per_step": 0.1,
        "update": "tau' = round(max(0, tau - decay_per_step), 3)",
        "rounding_decimals": 3, "clamp": [0.0, None],
        "cadence": "per_full_turn", "order": "deposit_then_decay",
        "receiver_side_decay": True, "initial_field": "empty", "transmitted": True,
    }, {
        "note": "emit at the centre of a 7x7 board, then one decay",
        "emit_center": [3, 3],
        "emit_field": field,
        "after_one_decay": {k: round(max(0.0, v - 0.1), 3) for k, v in field.items()},
    })


# The book's figure-4 kernel, reproduced as the doc's preimage (see module docstring).
BOOK_KERNEL_ROWS = [
    [0.04, 0.14, 0.2, 0.14, 0.04],
    [0.14, 0.42, 0.62, 0.42, 0.14],
    [0.2, 0.62, 0.9, 0.62, 0.2],
    [0.14, 0.42, 0.62, 0.42, 0.14],
    [0.04, 0.14, 0.2, 0.14, 0.04],
]


def scent_book_doc() -> dict:
    """``scent_model: multiplicative_book_v1`` -- PROMOTED, the book's own model."""
    return lock_doc("scent_model", "multiplicative_book_v1", {
        "field_size": 5, "center_intensity": 0.9, "decay_rho": 0.1,
        "kernel": [list(row) for row in BOOK_KERNEL_ROWS],
        "kernel_source": "book v3.0.0 figure 4 — printed values, verbatim lookup",
        "decay": "multiplicative",
        "update": "tau' = clamp((1 - rho) * tau + kernel_delta, 0, center_intensity)",
        "evaluation_order": "(1 - rho) * tau + delta, then clamp",
        "rounding_decimals": None, "clamp": [0.0, 0.9],
        "cadence": "per_full_turn", "order": "decay_then_deposit",
        "receiver_side_decay": False, "initial_field": "empty", "transmitted": False,
    }, {
        "note": "the clamp case: a saturated cell decays, then takes an adjacent deposit",
        "tau": 0.9, "delta": 0.62, "raw": (1 - 0.1) * 0.9 + 0.62, "clamped": 0.9,
    })


def wire_reference_doc() -> dict:
    """``wire_shape: reference-v3`` -- PROMOTED, and the only shape this peer speaks."""
    return lock_doc("wire_shape", "reference-v3", {
        "tools": ["negotiate", "receive_turn", "submit_audit", "receive_control"],
        "messages_per_half_turn": 1, "smell_grid_on_wire": True,
        "move_revealed": "at_audit", "replicated_engines": False,
        "phases": "all four of book ch.5, with Reveal deferred to the audit boundary",
        "rival_position_computable_live": False,
    }, {
        "note": "one turn message per half-turn; the move is sealed, the field is sent",
        "turn_message_keys": ["step", "commit", "hint", "smell_grid", "barrier_placed"],
    })


def wire_bookletter_doc() -> dict:
    """``wire_shape: bookletter-v3`` -- PROPOSED; registered so it can be RECOGNISED.

    We never declare it: the kit records four of its preimages as unpinned, so a peer
    claiming to speak it would be claiming to bind what the kit says is not bound.
    """
    return lock_doc("wire_shape", "bookletter-v3", {
        "messages_per_half_turn": 2, "message_kinds": ["commit", "reveal"],
        "smell_grid_on_wire": False, "move_revealed": "per_half_turn",
        "replicated_engines": True, "commit_order": "police_first",
        "withheld_until_audit": ["nonce", "verdict"],
        "sealed_payload_fields": ["step", "role", "sub_game", "state_digest", "action",
                                  "hint", "verdict"],
        "audit_message_keys": ["end_state_digest", "group_id", "nonces", "verdicts"],
        "rival_position_computable_live": True,
        "unpinned_preimages": ["state_digest", "end_state_digest", "config_sha256",
                               "terms_signature"],
    }, {
        "note": "contributed by anrbj666 (Alon Engel, Renat Karimov), kit issue #6; the commit "
                "layer reproduces under the section-3 construction over the full 7-field "
                "payload, the four preimages above are not yet pinned",
        "commit_construction": "SHA256(canonical(payload) + '|' + nonce)",
    })
