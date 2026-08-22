"""Shape refusals for the four `reference-v3` messages -- decided BEFORE any state change.

`turn_problems` is a line-by-line port of the league kit's `verify_vectors.py:335-372`
(`ref_turn_validate`), pinned by every case of `vectors/turn_message.json` §validation.
Two properties of that function are load-bearing and are preserved here: EVERY problem is
named (joined with `"; "`), not just the first, so a peer fixes its encoder in one round
trip; and an UNKNOWN key is tolerated -- the extension seam a receiver cannot refuse
without a flag day. A missing required key is never defaulted: a defaulted `commit` is a
move the sender never sealed.

WHAT `strict=True` ADDS, AND WHY IT IS A KWARG. The reference accepts `step == 0` and any
non-empty `sender`, while the same fixture's field notes say each peer numbers its own
chain `1..max_steps` and that `sender` is `'police' | 'thief'`. Our receiver refuses those
two off-spec shapes (`strict=True`, the default) because a step-numbering disagreement
desyncs silently and no gate catches it. `strict=False` reproduces the reference verdict
byte for byte, which is what the vector tests assert -- and the extra checks are appended
only where the base rule did NOT already fire, so all seven vector verdicts are identical
under both settings.
"""

from __future__ import annotations

#: Wire-shape tokens used as `WireRefusal.code` (structural names, not values).
TURN_SHAPE = "turn_message"
AUDIT_SHAPE = "audit_payload"
NEGOTIATION_SHAPE = "negotiation"

#: turn_message.json §turn_message.required / .optional, verbatim and in order.
TURN_REQUIRED = ("step", "sender", "hint", "smell_grid", "commit", "timestamp")
TURN_OPTIONAL = ("barrier_placed", "capture_claim", "claim_response", "win_claim")
AUDIT_REQUIRED = ("sender", "records", "result_claim")
NEGOTIATION_REQUIRED = ("terms", "nonce", "signature", "group_id")
#: Negotiation extras that ride BESIDE `terms`; shape only -- semantics belong to NEG.
NEGOTIATION_OPTIONAL_STR = (
    "role", "info_mode", "game_uid", "scent_model_sha256",
    "wire_shape_sha256", "info_mode_sha256", "smell_binding_sha256",
)
#: turn_message.json field_notes: "sender": "'police' | 'thief'".
SENDERS = ("police", "thief")
HEX_DIGITS = "0123456789abcdef"
#: verify_vectors.py:363 -- a sha256 commit is exactly 64 lowercase hex chars.
COMMIT_HEX_LEN = 64
#: A wire cell is [row, col] (KIT-CONTRACTS §1).
CELL_LEN = 2
#: field_notes: "each peer numbers its OWN chain 1..max_steps" -- strict mode only.
FIRST_STEP = 1
ACCEPT = "accept"


def _is_int(value: object) -> bool:
    """True for a real int -- `bool` is excluded, as the reference excludes it."""
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: object) -> bool:
    """True for a non-bool int/float: a stringified intensity poisons the physics check."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_cell(value: object) -> bool:
    """True for a 2-element list/tuple of non-bool ints."""
    return (
        isinstance(value, (list, tuple))
        and len(value) == CELL_LEN
        and all(_is_int(item) for item in value)
    )


def _filled_str(value: object) -> bool:
    """True for a non-empty str."""
    return isinstance(value, str) and bool(value)


def turn_problems(raw: dict, *, strict: bool = True) -> list[str]:
    """Every reason an inbound TurnMessage is inadmissible, in reference order."""
    if not isinstance(raw, dict):
        return [f"{TURN_SHAPE}: required object"]
    problems: list[str] = []
    step = raw.get("step")
    if not _is_int(step) or step < 0:
        problems.append("step: required non-negative int")
    elif strict and step < FIRST_STEP:
        problems.append("step: required >= 1")
    for name in ("sender", "timestamp"):
        value = raw.get(name)
        if not _filled_str(value):
            problems.append(f"{name}: required non-empty str")
        elif strict and name == "sender" and value not in SENDERS:
            problems.append("sender: required 'police' or 'thief'")
    if not isinstance(raw.get("hint"), str):
        problems.append("hint: required str (may be empty)")
    grid = raw.get("smell_grid")
    if not isinstance(grid, dict) or not all(
        isinstance(key, str) and _is_number(value) for key, value in grid.items()
    ):
        problems.append("smell_grid: required dict of 'r,c' -> number")
    commit = raw.get("commit")
    if not (
        isinstance(commit, str)
        and len(commit) == COMMIT_HEX_LEN
        and all(char in HEX_DIGITS for char in commit)
    ):
        problems.append("commit: required 64-char lowercase hex")
    for name in ("barrier_placed", "capture_claim"):
        cell = raw.get(name)
        if cell is not None and not _is_cell(cell):
            problems.append(f"{name}: optional [row, col] of ints, or null")
    return problems


def turn_verdict(raw: dict, *, strict: bool = True) -> str:
    """`"accept"`, or every problem joined with `"; "` -- the reference return shape."""
    problems = turn_problems(raw, strict=strict)
    return ACCEPT if not problems else "; ".join(problems)


def audit_problems(raw: dict) -> list[str]:
    """Shape refusals for an AuditPayload: sender, records, result_claim.

    `records` must be a list of objects because the opponent re-hashes each one; what is
    INSIDE them is SEAL's audit port to judge, not this layer's.
    """
    if not isinstance(raw, dict):
        return [f"{AUDIT_SHAPE}: required object"]
    problems: list[str] = []
    if not _filled_str(raw.get("sender")):
        problems.append("sender: required non-empty str")
    records = raw.get("records")
    if not isinstance(records, list) or not all(isinstance(item, dict) for item in records):
        problems.append("records: required list of objects")
    if not _filled_str(raw.get("result_claim")):
        problems.append("result_claim: required non-empty str")
    return problems


def negotiation_problems(raw: dict) -> list[str]:
    """Shape refusals for a Negotiation greeting -- TYPES ONLY.

    Signature verification, the pairing truth table, uid declaration and the SPAR-N codes
    are NEG's; a shape check that also judged them would refuse a greeting twice, in two
    vocabularies. Absent optional keys are silence, never a refusal.
    """
    if not isinstance(raw, dict):
        return [f"{NEGOTIATION_SHAPE}: required object"]
    problems: list[str] = []
    if not isinstance(raw.get("terms"), dict):
        problems.append("terms: required object")
    for name in ("nonce", "signature", "group_id"):
        if not _filled_str(raw.get(name)):
            problems.append(f"{name}: required non-empty str")
    if not isinstance(raw.get("identity", {}), dict):
        problems.append("identity: optional object")
    number = raw.get("sub_game_number")
    if number is not None and not _is_int(number):
        problems.append("sub_game_number: optional int, or null")
    for name in NEGOTIATION_OPTIONAL_STR:
        value = raw.get(name)
        if value is not None and not isinstance(value, str):
            problems.append(f"{name}: optional str, or null")
    return problems
