"""The `_schema` prose each counted artifact carries, and the group-block seal.

Split out of `artifacts.py` for the 150-line rule; the writers there are the
only caller.

THE PROSE IS OURS, NOT THE KIT'S, AND THAT IS DELIBERATE. The kit's example
bundle carries a `_schema` line in every file, and copying those four strings
verbatim was the obvious move — until two of them turned out to be claims
rather than descriptions. Its log says "The nonces are DERIVABLE BY DESIGN",
true of a fixture that must regenerate byte-identically and false of every
record we seal (`secrets.token_hex(16)`). Its result says "The league fields
below are ARMED because this is a counted series", which is a posture claim
frozen into a constant: emitted from an uncounted warm-up it is a false
declaration under App. E rules 37-38 — the exact bug class the kit's own
README warns a team about two paragraphs later.

So each string below describes the FORMAT and asserts nothing about the run
that produced the bytes. The posture lives where it can be told the truth: in
the caller-supplied `league` block.
"""

from __future__ import annotations

from pursuit.kit.canonical import canonical_hash

#: Sign-then-insert prefix. The declaration's per-group `signature` carries it;
#: the consensus signature (`pursuit.kit.consensus`) is a bare digest.
SIGNATURE_PREFIX = "sha256:"

_HARDWARE_KEY = "hardware_spec"
_HARDWARE_DIGEST_KEY = "hardware_spec_sha256"
_SIGNATURE_KEY = "signature"

DECLARATION_SCHEMA = (
    "Pre-game declaration: everything fixed across the series - identity, members, repos, "
    "MCP endpoints, both teams' hardware specs, LLM model and token cap (book ch.5 step-0; "
    "section 9.3.3). Per-group `signature` is sign-then-insert over the block's canonical "
    "form. No end time: a pre-game declaration cannot know one."
)

CONFIG_SCHEMA = (
    "Per-sub-game config: the flat 14-key negotiated terms inline, so a checker can "
    "RE-DERIVE the game_uid rather than merely confirm it is consistent. `config_sha256` is "
    "the compact canonical hash of those terms; the pre-game AGREEMENT SIGNATURE is a "
    "different construction (it binds a nonce) and rides the wire, not this artifact."
)

LOG_SCHEMA = (
    "Per-sub-game log: every step of both sides sealed commit-reveal, disclosed after the "
    "game. `step`, `sub_game` and `role` sit inside the signed payload. Static team metadata "
    "is not repeated here - it lives in the declaration; join by game_uid. Nonces are "
    "secrets.token_hex(16): a guessable one would let an opponent open a commit before we "
    "reveal it, and the commitment would hide nothing."
)

RESULT_SCHEMA = (
    "Final series result - the binding report. EMAIL THE COMPACT CANONICAL BYTES, never this "
    "pretty-print. The aggregate is derived from the sub-game rows, not restated. The league "
    "block states whether this series is counted; the league fields under `final_result` are "
    "armed only when it is."
)


def sign_group_block(block: dict) -> dict:
    """Return a copy of a declaration group block, sealed.

    Adds `hardware_spec_sha256` (the compact canonical hash of `hardware_spec`,
    when that key is present — there is no fixed hardware schema, so we hash
    whatever is declared), then appends `signature` as
    `"sha256:" + canonical_hash(block)` over the block **before** its own
    signature key joins it. Any signature already present is dropped first, so
    re-sealing an edited block never hashes a stale digest into the new one.

    Raises TypeError if *block* is not a dict — a signature over the wrong type
    would be a well-formed digest of nothing.
    """
    if not isinstance(block, dict):
        raise TypeError(f"a group block must be a dict, got {type(block).__name__!r}")
    sealed = {k: v for k, v in block.items() if k != _SIGNATURE_KEY}
    if _HARDWARE_KEY in sealed:
        sealed[_HARDWARE_DIGEST_KEY] = canonical_hash(sealed[_HARDWARE_KEY])
    sealed[_SIGNATURE_KEY] = SIGNATURE_PREFIX + canonical_hash(sealed)
    return sealed
