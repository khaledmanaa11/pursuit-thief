"""The four message shapes of `wire_shape: reference-v3`, plus their inbound gate.

Field names, defaults and wire semantics mirror the league kit's `sparring/proto/messages.py`
EXACTLY -- a renamed field is an interop failure no gate on either side reports. Two wire
conventions differ between the shapes on purpose and are preserved:

* TurnMessage/ControlMessage/AuditPayload emit explicit `null`s (`asdict`), matching the
  reference's own wire, so a first meeting has less to guess about.
* Negotiation OMITS `None` -- an undeclared lock or uid is SILENCE, and a `null` in its
  place invites the far side to compare against it.

`from_wire` ignores unknown keys (the extension seam) but does NOT default missing required
ones: `TypeError` names the field, because a defaulted `commit` is a move nobody sealed.

The refusal rules live in `messages_validate` so this file stays the shapes; `validate_turn`
is the only entry point a receiver should use before touching state.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import TypeVar

from pursuit.kit.messages_validate import (
    AUDIT_SHAPE,
    NEGOTIATION_SHAPE,
    TURN_SHAPE,
    audit_problems,
    negotiation_problems,
    turn_problems,
)

W = TypeVar("W", bound="_Wire")


class _Wire:
    """`to_wire`/`from_wire` shared by the four shapes (Table 5: no duplication)."""

    def to_wire(self) -> dict:
        """The wire dict, `None`s included."""
        return asdict(self)

    @classmethod
    def from_wire(cls: type[W], data: dict) -> W:
        """Build from a wire dict, ignoring unknown keys; missing required -> TypeError."""
        known = set(cls.__dataclass_fields__)  # type: ignore[attr-defined]
        return cls(**{key: value for key, value in data.items() if key in known})


@dataclass
class TurnMessage(_Wire):
    """One half-turn. The commit is sent; the nonce is withheld until the audit."""

    step: int
    sender: str                                # "police" | "thief"
    commit: str
    hint: str
    smell_grid: dict[str, float] = field(default_factory=dict)
    timestamp: str = ""
    barrier_placed: list[int] | None = None    # public by rule: declared truthfully
    capture_claim: list[int] | None = None     # police only: "I claim you are at [r,c]"
    claim_response: dict | None = None         # thief's obligatory honest answer
    win_claim: dict | None = None              # thief's {"type": "survival"}


@dataclass
class ControlMessage(_Wire):
    """Out-of-band signalling -- and the only way a refusal can travel.

    Every tool in this shape returns `{"ok": True}`, so a refusal cannot be a return value.
    """

    kind: str                          # "enable" | "status" | "restart" | "quit"
    sender: str
    sub_game_number: int = 1
    status: str = ""
    step_budget: float = 0.0
    payload: dict | None = None


@dataclass
class AuditPayload(_Wire):
    """End-of-game reveal: every record with its nonce, for the OPPONENT to re-hash."""

    sender: str
    records: list[dict]
    result_claim: str                  # "capture" | "survival" | "timeout"


@dataclass
class Negotiation(_Wire):
    """The pre-game greeting.

    `terms` is the flat SIGNED set -- the pairing fields and the locked-model declarations
    ride BESIDE it, never inside, because a key added there breaks the signature.
    """

    terms: dict
    nonce: str
    signature: str
    group_id: str
    role: str | None = None                  # SPEC §7.2
    sub_game_number: int | None = None       # SPEC §7.2
    identity: dict = field(default_factory=dict)
    scent_model_sha256: str | None = None    # SPEC §7
    wire_shape_sha256: str | None = None
    info_mode_sha256: str | None = None      # the comparable (PROMOTED) form
    smell_binding_sha256: str | None = None  # SPEC §7.4 -- declaring `unbound` out loud
    info_mode: str | None = None             # bare string: uncomparable to a hash, so silence
    game_uid: str | None = None              # SPEC §7.3

    def to_wire(self) -> dict:
        """Omit `None`: an undeclared field is silence, not a null to compare against."""
        return {key: value for key, value in asdict(self).items() if value is not None}


class WireRefusal(Exception):  # noqa: N818 -- name fixed by the KIT-CONTRACTS §3 MSG contract
    """An inbound message refused on SHAPE, before any state change.

    `code` names the wire shape that refused (`turn_message`, `audit_payload`,
    `negotiation`); `message` is the reference's own problem string, every problem joined
    with `"; "`. It is an exception rather than a return value because the tools layer
    answers `{"ok": True}` to everything -- a refusal that is not raised is a refusal that
    is silently applied.
    """

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


def _gate(code: str, problems: list[str]) -> None:
    """Raise `WireRefusal` naming every problem, or return."""
    if problems:
        raise WireRefusal(code, "; ".join(problems))


def validate_turn(raw: dict, *, strict: bool = True) -> TurnMessage:
    """Refuse or accept an inbound turn; `strict=False` is the reference verdict verbatim."""
    _gate(TURN_SHAPE, turn_problems(raw, strict=strict))
    return TurnMessage.from_wire(raw)


def validate_audit(raw: dict) -> AuditPayload:
    """Refuse or accept an inbound audit payload (shape only -- SEAL re-hashes it)."""
    _gate(AUDIT_SHAPE, audit_problems(raw))
    return AuditPayload.from_wire(raw)


def validate_negotiation(raw: dict) -> Negotiation:
    """Refuse or accept an inbound greeting on SHAPE only; semantics are NEG's."""
    _gate(NEGOTIATION_SHAPE, negotiation_problems(raw))
    return Negotiation.from_wire(raw)
