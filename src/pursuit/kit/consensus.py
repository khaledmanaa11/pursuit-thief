"""The settlement consensus signature — the release's SECOND canonical form.

Every other hash in `reference-v3` uses the compact canonical form
(`pursuit.kit.canonical`). This one, and only this one, uses `json.dumps`'
DEFAULT separators `(", ", ": ")` with `sort_keys=True, ensure_ascii=False`
(kit `vectors/report_consensus.json`, status CORE). A team that signs the
compact form produces a digest that cannot match its opponent's at the exact
moment both sides must agree, so the two forms are kept in two modules with
two names and are never reachable from one another.

The PREIMAGE is a second, independent choice the book leaves open, and the
wrong choice can never match either. The interoperable scope (kit SPEC §6,
`examples/gen_pairing_artifacts.py:287-292`) is exactly:

    {game_id, aggregate(5 keys), sub_games: [rows of exactly 5 keys]}

`tie` is deliberately NOT one of the row keys — it lives in the document row
and outside the hash. The kit signed a six-key row including it from
2026-08-04 to 2026-08-13 and it matched nothing ever played. `tie` is
derivable (`winner_group is None`) and the tie COUNT is already inside the
signed aggregate, so the trim loses nothing. The league fields
(`games_played_including_this`, `first_meeting_between_groups`,
`diversity_reward_applied`, `tokens_total_series`) are outside the aggregate
on purpose: a game count is each team's own unverifiable claim, and a
per-side value inside a shared preimage makes agreement impossible.

Sign-then-insert: the digest is computed BEFORE the signature key joins the
document, so the field is excluded from its own preimage.
"""

from __future__ import annotations

import hashlib
import json

from pursuit.network.config_hash import digests_match

#: The signature key, byte-for-byte from the kit vector. 22 Hebrew characters
#: and two ASCII underscores; the VALUE carries no `sha256:` prefix (the
#: declaration's per-group `signature` does — they are different fields).
CONSENSUS_KEY = "חתימת_קונסנזוס_משותפת"

#: The English-keyed spelling of the same digest, used by the counted result
#: artifact: `{"sha256": <hex>, "confirmed": <bool>}`.
MUTUAL_KEY = "mutual_agreement"

#: `final_result`'s aggregate half — the only part of it inside the preimage.
AGGREGATE_KEYS = ("total_score", "sub_games_won", "ties", "winner_group", "series_tie")

#: The trimmed sub-game row. Exactly these five, in no particular order
#: (`sort_keys=True` settles the serialization).
ROW_KEYS = ("sub_game_number", "roles", "result", "winner_group", "score")

_SOURCE = "the result artifact"


def spaced_str(obj: object) -> str:
    """The spaced canonical text: `sort_keys`, raw UTF-8, DEFAULT separators.

    Raises TypeError for anything `json` cannot serialise — a silent coercion
    would move the digest.
    """
    return json.dumps(obj, sort_keys=True, ensure_ascii=False)


def consensus_signature(scope: object) -> str:
    """SHA-256 hex of `spaced_str(scope)` encoded UTF-8.

    Takes any JSON-serialisable body: the pinned vectors sign whole Hebrew-keyed
    report bodies, while our counted result signs `consensus_scope(result)`.
    """
    return hashlib.sha256(spaced_str(scope).encode("utf-8")).hexdigest()


def _require(mapping: dict, key: str, *, source: str) -> object:
    """Return `mapping[key]`, or raise KeyError naming the offending field."""
    if not isinstance(mapping, dict):
        raise TypeError(f"{source} must be a dict, got {type(mapping).__name__!r}")
    if key not in mapping:
        raise KeyError(f"Required key '{key}' missing from {source}")
    return mapping[key]


def consensus_scope(result: dict) -> dict:
    """Trim a counted result document down to the shared consensus preimage.

    Reads `game_id`, the five aggregate keys of `final_result`, and the five
    trimmed keys of every `sub_games` row. Anything absent raises KeyError
    naming it: a defaulted aggregate key is a settlement both sides believe
    they agreed on and did not.
    """
    final = _require(result, "final_result", source=_SOURCE)
    rows = _require(result, "sub_games", source=_SOURCE)
    if not isinstance(rows, list):
        raise TypeError(f"{_SOURCE} field 'sub_games' must be list, got {type(rows).__name__!r}")
    aggregate = {k: _require(final, k, source="final_result") for k in AGGREGATE_KEYS}
    trimmed = []
    for index, row in enumerate(rows):
        where = f"sub_games[{index}]"
        trimmed.append({k: _require(row, k, source=where) for k in ROW_KEYS})
    return {
        "game_id": _require(result, "game_id", source=_SOURCE),
        "aggregate": aggregate,
        "sub_games": trimmed,
    }


def result_signature(result: dict) -> str:
    """The settlement digest of one counted result: sign its consensus scope."""
    return consensus_signature(consensus_scope(result))


def sign_result(result: dict) -> dict:
    """Return a copy of *result* carrying `CONSENSUS_KEY` **last**.

    Sign-then-insert: any signature already present is dropped before the new
    one is computed, and the digest is taken over the trimmed scope rather than
    the document, so the key can never contaminate its own preimage.
    """
    if not isinstance(result, dict):
        raise TypeError(f"sign_result requires a dict, got {type(result).__name__!r}")
    signed = {k: v for k, v in result.items() if k != CONSENSUS_KEY}
    signed[CONSENSUS_KEY] = result_signature(signed)
    return signed


def mutual_agreement(result: dict, *, confirmed: bool) -> dict:
    """The English-keyed settlement block for a counted result artifact.

    `confirmed` has no default on purpose: it asserts that the OPPONENT's
    report carries this same digest, which is a claim about someone else's
    bytes. Rules 16/22 make an unearned `true` here a false declaration, so the
    caller states it or the call fails.
    """
    if not isinstance(confirmed, bool):
        raise TypeError(f"confirmed must be bool, got {type(confirmed).__name__!r}")
    return {"sha256": result_signature(result), "confirmed": confirmed}


def verify_signed_result(signed: dict) -> bool:
    """Re-derive a signed result's settlement digest and compare it.

    Pop the key, re-serialize spaced, re-hash — the kit's stated verification.
    The compare goes through `digests_match` (`secrets.compare_digest`), this
    project's single digest-comparison idiom. A document with no signature key
    raises KeyError rather than returning False: "unsigned" and "forged" are
    different verdicts and must not collapse into one.
    """
    claimed = _require(signed, CONSENSUS_KEY, source="the signed result")
    if not isinstance(claimed, str):
        raise TypeError(f"{CONSENSUS_KEY} must be str, got {type(claimed).__name__!r}")
    body = {k: v for k, v in signed.items() if k != CONSENSUS_KEY}
    return digests_match(result_signature(body), claimed)
