"""Which of our two seats owns an inbound kit call -- the whole decision, pure.

Split from `gateway.py` at the Segal Table 5 ceiling on the precedent
`kit/kit_config_fields.py` set: the router keeps the forwarding and the async
plumbing, this module keeps the arithmetic, so the schedule can be asserted
without a client, a server or an event loop anywhere near it.

THE SCHEDULE IS DERIVED FROM THE GREETING, NEVER FROM A COUNTER WE KEEP.
`natural_role(ours, theirs)` reads the alphabetical order of the two group ids
(the `game_id` sort) and `role_for(natural, n)` alternates it: odd sub-games
play the natural seat, even ones the other. Both come from `kit/outcome.py` --
the same two functions our role processes use to decide which sub-games they
play -- so the gateway cannot develop its own opinion about the schedule.

WHY A NONCE FALLBACK EXISTS. `sub_game_number` is optional on the kit's own
`Negotiation` (SPEC section 7.2, and NEG's "omission never refuses"), but the
gateway cannot route without it. The kit's handshake builds the greeting nonce
as `f"{n:032x}"` -- the sub-game number in 32 hex digits (fact sheet E section
2.1) -- so a greeting that omits the field still carries the number, and reading
it there is recovery from the opponent's own data rather than a guess of ours. A
nonce of any other width is NOT decoded: an opponent free-riding on a random
nonce would otherwise be routed to a seat chosen by chance.
"""

from __future__ import annotations

from pursuit.kit.outcome import Role, natural_role, role_for
from pursuit.kit.tools import OK_KEY

GROUP_ID_KEY = "group_id"
IDENTITY_KEY = "identity"
NONCE_KEY = "nonce"
SUB_GAME_KEY = "sub_game_number"
REFUSED_KEY = "refused"

#: Width of the kit's greeting nonce (`f"{n:032x}"`, fact sheet E section 2.1).
#: A format width, not a game quantity -- nothing in `docs/PARAMETERS.md` names it.
NONCE_HEX_DIGITS = 32

#: The refusal an opponent gets for a turn, audit or control that arrives before
#: any greeting has told us which seat is playing. Spelled once, here.
NO_CURRENT = "no active sub-game"


def refusal(reason: str) -> dict:
    """A FRESH negative answer -- the gateway's only shape for "I did not do that".

    `{"ok": False}` rather than a raised error because every tool in this wire
    answers `{"ok": True}`; an exception out of a handler reaches the opponent as
    an opaque schema failure at the moment they most need a reason.
    """
    return {OK_KEY: False, REFUSED_KEY: reason}


def their_group_id(message: dict) -> str:
    """The opponent's group id out of a greeting, top level first, then `identity`.

    Raises
    ------
    TypeError
        If *message* is not a JSON object.
    KeyError
        If neither place carries a non-empty string.
    """
    if not isinstance(message, dict):
        raise TypeError(f"a greeting must be a JSON object, got {type(message).__name__}")
    value = message.get(GROUP_ID_KEY)
    if value is None:
        identity = message.get(IDENTITY_KEY)
        value = identity.get(GROUP_ID_KEY) if isinstance(identity, dict) else None
    if not isinstance(value, str) or not value:
        raise KeyError(
            f"greeting carries no usable '{GROUP_ID_KEY}' (checked the top level and "
            f"'{IDENTITY_KEY}'), so there is no group order to route by"
        )
    return value


def _from_nonce(nonce: object) -> int:
    """The sub-game number encoded in a kit greeting nonce, or a loud refusal."""
    if not isinstance(nonce, str) or len(nonce) != NONCE_HEX_DIGITS:
        raise KeyError(
            f"greeting declares no '{SUB_GAME_KEY}' and its '{NONCE_KEY}' is not the "
            f"kit's {NONCE_HEX_DIGITS}-hex-digit form, so the sub-game is unknowable"
        )
    try:
        return int(nonce, 16)
    except ValueError as exc:
        raise ValueError(f"greeting '{NONCE_KEY}' is not hexadecimal: {exc}") from exc


def sub_game_number(message: dict) -> int:
    """Which sub-game this greeting opens: the declared field, else the nonce.

    Raises
    ------
    TypeError
        If a declared `sub_game_number` is not an int.
    KeyError, ValueError
        If it is absent and the nonce cannot supply it.
    """
    declared = message.get(SUB_GAME_KEY)
    if declared is None:
        return _from_nonce(message.get(NONCE_KEY))
    if isinstance(declared, bool) or not isinstance(declared, int):
        raise TypeError(
            f"greeting '{SUB_GAME_KEY}' must be an int, got {type(declared).__name__}"
        )
    return declared


def route_for_greeting(our_group_id: str, message: dict) -> tuple[Role, int]:
    """`(the seat that plays it, the sub-game number)` for one inbound greeting.

    Raises
    ------
    TypeError, KeyError, ValueError
        Exactly what `their_group_id`, `sub_game_number`, `natural_role` and
        `role_for` raise -- every one of them naming the offending field. The
        caller turns these into a refusal; nothing here decides on a default.
    """
    natural = natural_role(our_group_id, their_group_id(message))
    number = sub_game_number(message)
    return role_for(natural, number), number


def decision_line(tool: str, role: Role, number: int | None) -> str:
    """One log line: the routing decision and NOTHING out of the message.

    Rules 8-9 territory. The gateway sees both seats' traffic, so a log that
    echoed bodies would be the one file in this project holding the true board
    state. It carries the tool, the seat and the sub-game; never a commit, a
    hint, a smell grid or a claim.
    """
    return f"kit gateway: {tool} -> our {role.value} seat (sub-game {number})"
