"""The league kit's ONE canonical form, and every id derived from it (kit SPEC §2-§4).

Ported behaviour-for-behaviour from the interop kit's `verify_vectors.py`
(`ref_commit` / `ref_terms_signature` / `ref_game_uid` / `ref_game_id`); the kit
itself was never executed. Its JSON vectors are copied verbatim under
`tests/unit/kit/vectors/` and every case is asserted there.

WHY THIS IS NOT `pursuit.network.config_hash.canonical_json`. That one omits
`ensure_ascii=False`, so it emits `\\uXXXX` escapes. Identical for the ASCII
config it hashes, fatal here: the opponent re-hashes our revealed payloads --
which carry a free-language `hint` that may be Hebrew or emoji -- at the
end-of-game audit, and an escaped byte there reads as tampering and voids the
match for BOTH sides. The v1.00 protocol keeps its form; the kit wire keeps
this one; neither is allowed to call the other.

Two more pinned bytes, both invisible to self-testing (sign and verify with the
same wrong rule and every local test still passes):

* the commit separator is a SINGLE `|` (U+007C) between the canonical string and
  the nonce, and the nonce is NEVER a key inside the hashed object;
* `game_uid` formats the RAW first 16 digest bytes as a UUID. It does not stamp
  RFC-4122 version/variant bits, so the result is not a valid v4 UUID -- a port
  routed through a "uuid4 from bytes" helper produces a different, equally
  stable, equally self-consistent id that is wrong only cross-team.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import uuid

#: SHA256(canonical(payload) + SEAL_SEPARATOR + nonce). Not `||`, not a bare join.
SEAL_SEPARATOR = "|"
#: `game_id` joins the SORTED pair -- never "<us>-vs-<them>", which yields a
#: different id on each side of one match and two unjoinable artifact sets.
GAME_ID_JOINER = "-vs-"
#: Bytes of the digest that become the uid, and bytes of entropy per nonce.
UID_DIGEST_BYTES = 16
NONCE_BYTES = 16


def canonical_str(obj: object) -> str:
    """Return the kit's canonical JSON text for *obj*.

    `sort_keys=True` (by Unicode CODE POINT, which is what Python's `sorted`
    does -- a UTF-16 code-unit sort orders astral vs high-BMP keys the other
    way), `ensure_ascii=False`, and compact separators. Floats keep Python's
    shortest round-trip repr: `0.1`, `6.0` (not `6`), `1e-07`, `1e+16`.

    Raises TypeError for an object json cannot serialise (a set, a tuple key,
    a dataclass) -- fail loud, since a silent coercion would change the hash.
    """
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def canonical_bytes(obj: object) -> bytes:
    """UTF-8 bytes of `canonical_str(obj)` -- the exact bytes that get hashed."""
    return canonical_str(obj).encode("utf-8")


def canonical_hash(obj: object) -> str:
    """SHA-256 hex digest of `canonical_bytes(obj)`."""
    return hashlib.sha256(canonical_bytes(obj)).hexdigest()


def _require_str(name: str, value: object) -> str:
    """Return *value* as `str`, or raise TypeError naming the offending field.

    Guarding rather than interpolating is the point: `f"...|{nonce}"` would
    happily render an int as `123` and produce a hash nobody can reproduce.
    Peer-supplied fields therefore reach here type-checked, and a caller
    verifying an OPPONENT's revealed record must treat this TypeError as a
    failed verification, never let it escape and kill the audit.
    """
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a str, got {type(value).__name__}")
    return value


def commit(payload: dict, nonce: str) -> str:
    """Seal one half-turn: `SHA256(canonical(payload) + "|" + nonce)`.

    Only the returned hex crosses the wire during play; the nonce is withheld
    until the audit, where both peers re-hash every revealed (payload, nonce).

    The two published alternatives -- the book's ch.5 listing, which seals the
    nonce INSIDE the object, and its audit snippet, which hashes only
    `nonce|move` -- produce different digests and are checked against in
    `test_canonical_vectors.py`. Raises TypeError on a non-`str` nonce.
    """
    return hashlib.sha256(
        f"{canonical_str(payload)}{SEAL_SEPARATOR}{_require_str('nonce', nonce)}".encode()
    ).hexdigest()


def terms_signature(terms: dict, nonce: str) -> str:
    """Sign the agreed terms -- the same construction as `commit`.

    *terms* is the FLAT, closed 14-key set. Each peer signs with its own nonce
    and the opponent re-verifies over the terms it received using the signer's
    nonce, so any serialization difference surfaces as a refusal at the
    handshake instead of a tamper verdict after the games.
    """
    return commit(terms, nonce)


def _sorted_pair(group_a: str, group_b: str) -> list[str]:
    """The two group ids in code-point order -- the term both ids share."""
    return sorted([_require_str("group_a", group_a), _require_str("group_b", group_b)])


def game_uid(terms: dict, group_a: str, group_b: str) -> str:
    """The deterministic match uid both peers derive with no round-trip.

    `UUID(SHA256(canonical(terms) + "|" + lo + "|" + hi).digest()[:16])`, raw
    bytes, no version/variant stamping (see the module docstring).

    *terms* MUST be the flat negotiated 14-key set. Passing the wider config
    object it was extracted from yields a uid that is stable and consistent
    across all four of our own artifacts and matches the opponent's on none of
    them -- the failure the kit records as having actually happened.
    """
    seed = f"{canonical_str(terms)}{SEAL_SEPARATOR}{SEAL_SEPARATOR.join(_sorted_pair(group_a, group_b))}"
    digest = hashlib.sha256(seed.encode("utf-8")).digest()[:UID_DIGEST_BYTES]
    return str(uuid.UUID(bytes=digest))


def game_id(group_a: str, group_b: str) -> str:
    """`"-vs-".join(sorted(pair))` -- the id naming all four artifact files."""
    return GAME_ID_JOINER.join(_sorted_pair(group_a, group_b))


def new_nonce() -> str:
    """A fresh 32-hex-character (128-bit) nonce from `secrets`.

    One per sealed record. `random`/seeded nonces (which the kit's own sparring
    peer uses, deliberately, for reproducible self-play) let an opponent recover
    a sealed move before it is revealed: the commit then hides nothing at all.
    """
    return secrets.token_hex(NONCE_BYTES)
