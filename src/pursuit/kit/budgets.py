"""The timing budgets kit mode runs on, and the reconciliation that refuses a lethal set.

Split out of `kit/deadlines.py` at the 150-line gate (Segal Table 5: split, never compress).
`deadlines.py` re-exports every name here, so callers keep ONE import path.

NO LEAF HAS A DEFAULT, ON PURPOSE. The kit's own `turn_timeout` is 180 s, which is deliberate
practice-peer leniency rather than the book's 30 s response timeout; a default compiled into
source is exactly how the wrong one wins on league day. `from_mapping` reads
`config/<role>/kit.json` -> `budgets` and raises `KeyError` naming the missing key.

THE TWO RECONCILIATION RULES THAT SURVIVE OUR FIELD SET. The kit checks five, but three of
them constrain a `watchdog_timeout` / `connect_timeout` pair this project does not carry (our
transport give-up is `NetworkParams.response_timeout`). What is left is the pair that bites:
a poll cadence that can outlast the turn budget self-terminates a healthy waiting peer, and a
reorder window of zero converts an ordinary at-least-once retry race into a protocol
violation -- a self-inflicted technical loss that zeroes BOTH teams.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from pursuit.shared.loader_helpers import require_float, require_int

#: Named in the KeyError/TypeError raised by :meth:`Budgets.from_mapping`.
KIT_BUDGETS_SOURCE = "kit.json['budgets']"

#: The leaves that must be strictly positive, in the order they are reported.
POSITIVE_FIELDS = ("turn_timeout", "poll_interval", "audit_timeout", "negotiation_timeout")

#: Which config leaf each field is read from, first present spelling wins.
#:
#: TWO SPELLINGS, ONE FIELD, AND NEITHER IS A DEFAULT. The field names are pinned by the
#: KIT-CONTRACTS §3 INBOX contract; `config/<role>/kit.json` was written against the kit's own
#: wording, which calls the last two an audit/negotiation *wait*. Accepting both spellings is
#: how the two contracts are honoured at once -- when NEITHER is present it is still a
#: KeyError naming the field, so nothing is silently supplied.
FIELD_KEYS: dict[str, tuple[str, ...]] = {
    "turn_timeout": ("turn_timeout",),
    "poll_interval": ("poll_interval",),
    "inbound_buffer_limit": ("inbound_buffer_limit",),
    "audit_timeout": ("audit_timeout", "audit_wait"),
    "negotiation_timeout": ("negotiation_timeout", "negotiation_wait"),
}


def _present_key(data: dict, name: str, *, source: str) -> str:
    """The spelling actually used for `name`, or a KeyError naming the field."""
    spellings = FIELD_KEYS[name]
    for key in spellings:
        if key in data:
            return key
    accepted = "' or '".join(spellings)
    raise KeyError(f"Required key '{accepted}' missing from {source}")


class BudgetError(ValueError):
    """A set of budgets that would kill a healthy peer. Refuses to load."""


@dataclass(frozen=True)
class Budgets:
    """The five timing budgets, reconciled at construction.

    Every violation is reported at once, because a configuration is fixed in one pass or not
    at all.
    """

    turn_timeout: float
    poll_interval: float
    inbound_buffer_limit: int
    audit_timeout: float
    negotiation_timeout: float

    def __post_init__(self) -> None:
        problems = [
            f"{name} must be > 0, got {getattr(self, name)!r}"
            for name in POSITIVE_FIELDS
            if getattr(self, name) <= 0
        ]
        if self.poll_interval >= self.turn_timeout:
            problems.append(
                f"poll_interval ({self.poll_interval}) must be < turn_timeout "
                f"({self.turn_timeout}) -- a loop that beats once per poll would let a healthy "
                f"peer give up while a message was already in flight")
        if self.inbound_buffer_limit < 1:
            problems.append(
                f"inbound_buffer_limit ({self.inbound_buffer_limit}) must be >= 1 -- a receiver "
                f"with no reorder window turns an at-least-once retry race into a protocol "
                f"violation, which is a self-inflicted technical loss zeroing BOTH teams")
        if problems:
            raise BudgetError("timing budgets are not reconciled:\n  " + "\n  ".join(problems))

    @classmethod
    def from_mapping(
        cls, mapping: Mapping[str, object], *, source: str = KIT_BUDGETS_SOURCE
    ) -> Budgets:
        """Build from `kit.json["budgets"]`. No leaf has a default; absence is a KeyError."""
        data = dict(mapping)
        key = {name: _present_key(data, name, source=source) for name in FIELD_KEYS}
        return cls(
            turn_timeout=require_float(data, key["turn_timeout"], source=source),
            poll_interval=require_float(data, key["poll_interval"], source=source),
            inbound_buffer_limit=require_int(data, key["inbound_buffer_limit"], source=source),
            audit_timeout=require_float(data, key["audit_timeout"], source=source),
            negotiation_timeout=require_float(data, key["negotiation_timeout"], source=source),
        )
