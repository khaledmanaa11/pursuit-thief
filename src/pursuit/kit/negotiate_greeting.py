"""The OUTBOUND half of the handshake: who we say we are, and what we sign.

Split from `kit/negotiate.py` at the Segal Table 5 150-code-line ceiling, on the
`locks.py` / `locks_docs.py` precedent: the inbound decision order stays there, the
greeting we emit lives here, and `negotiate.py` re-exports everything so callers keep ONE
import path. The dependency runs one way -- this module never imports `negotiate`.

Everything below validates OUR OWN arguments, so it fails with `TypeError`/`ValueError`/
`KeyError` rather than a `SPAR-N` code: a refusal describes a stranger's greeting, and a
greeting we built wrong is a bug in this process, not a disagreement with the opponent.
"""

from __future__ import annotations

from pursuit.kit.canonical import game_uid, terms_signature
from pursuit.kit.config import KitConfig
from pursuit.kit.messages import Negotiation
from pursuit.kit.outcome import Role

#: The four negotiate extras that carry a lock declaration -- the keys `our_locks()` emits.
LOCK_WIRE_KEYS = ("scent_model_sha256", "wire_shape_sha256", "info_mode_sha256",
                  "smell_binding_sha256")
LOCK_SUFFIX = "_sha256"
#: Rule 49's two own-team repository slots, as `identity.repos` names them.
REPO_SLOTS = ("cop", "thief")


def require_text(label: str, value: object) -> str:
    """Return a non-empty `str`, or raise TypeError/ValueError naming *label*."""
    if not isinstance(value, str):
        raise TypeError(f"{label} must be a str, got {type(value).__name__}")
    if not value:
        raise ValueError(f"{label} must not be empty")
    return value


def require_sub_game(value: object) -> int:
    """Sub-games are numbered from 1; `bool` is not a sub-game number."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"sub_game_number must be an int, got {type(value).__name__}")
    if value < 1:
        raise ValueError(f"sub_game_number starts at the first sub-game, got {value}")
    return value


def build_identity(*, group_id: str, group_name: str, llm_model: str, repos: dict,
                   mcp_servers: dict, members) -> dict:
    """The greeting's `identity` block -- who we are, in the kit's own field names.

    `repos` MUST name both rule-49 own-team slots (`docs/RULES.md:98`); the caller reads
    them from `league.json`'s `own_cop`/`own_thief`. Nothing here is signed or compared,
    so nothing here can refuse a game -- which is exactly why a missing repo link would
    otherwise reach the opponent's declaration artifact unnoticed.

    Raises
    ------
    TypeError
        If a name is not a str, a mapping is not a dict, or a member is not a str.
    ValueError
        If a name is empty.
    KeyError
        If `repos` omits either repository slot.
    """
    for label, value in (("group_id", group_id), ("group_name", group_name),
                         ("llm_model", llm_model)):
        require_text(label, value)
    for label, mapping in (("repos", repos), ("mcp_servers", mcp_servers)):
        if not isinstance(mapping, dict):
            raise TypeError(f"identity {label} must be a dict, got {type(mapping).__name__}")
    absent = [slot for slot in REPO_SLOTS if slot not in repos]
    if absent:
        raise KeyError(f"identity repos must name both rule-49 own-team slots; missing {absent}")
    roster = [require_text("member", name) for name in members]
    return {"group_id": group_id, "group_name": group_name, "llm_model": llm_model,
            "mcp_servers": dict(mcp_servers), "members": roster,
            "repos": {slot: repos[slot] for slot in REPO_SLOTS}}


def declared_locks(locks: dict) -> dict:
    """The four `<family>_sha256` extras, absent ones as `None` (silence).

    An unknown key is a KeyError rather than a shrug: a mis-spelled family declares
    NOTHING, and a peer that declares nothing is never refused -- so the mistake is
    invisible on the wire and shows up only as an interop result nobody can explain.
    """
    if not isinstance(locks, dict):
        raise TypeError(f"locks must be a dict, got {type(locks).__name__}")
    unknown = sorted(set(locks) - set(LOCK_WIRE_KEYS))
    if unknown:
        raise KeyError(f"locks carries unknown key(s) {unknown}; expected "
                       f"{list(LOCK_WIRE_KEYS)}, the keys kit.locks.our_locks() emits")
    for key, value in locks.items():
        if value is not None and not isinstance(value, str):
            raise TypeError(f"locks[{key!r}] must be a hex str or absent, "
                            f"got {type(value).__name__}")
    return {key: locks.get(key) for key in LOCK_WIRE_KEYS}


def our_greeting(cfg: KitConfig, *, group_id: str, role: str, sub_game_number: int, nonce: str,
                 locks: dict[str, str], identity: dict,
                 opponent_group: str | None = None) -> Negotiation:
    """Our signed greeting for one sub-game.

    `game_uid` is declared IFF *opponent_group* is known -- it is a pure function of the
    terms and the two sorted ids, so first contact has nobody to derive it with. Omission
    never refuses, so declaring nothing on sub-game 1 is legal in both directions.

    The signed `terms` are the flat, closed 14 (`cfg.terms.terms_dict()`); the pairing
    fields, the lock hashes and the uid ride BESIDE them, never inside, because a key added
    to the signed object changes every peer's signature over the same constitution.

    Raises
    ------
    TypeError, ValueError, KeyError
        Naming the offending argument. `role` must be a `Role` value.
    """
    terms = cfg.terms.terms_dict()
    seat = Role(role)
    require_text("group_id", group_id)
    require_text("nonce", nonce)
    require_sub_game(sub_game_number)
    if not isinstance(identity, dict):
        raise TypeError(f"identity must be a dict, got {type(identity).__name__}")
    if opponent_group is not None:
        require_text("opponent_group", opponent_group)
    return Negotiation(
        terms=terms, nonce=nonce, signature=terms_signature(terms, nonce), group_id=group_id,
        role=seat.value, sub_game_number=sub_game_number, identity=identity,
        info_mode=cfg.info_mode,
        game_uid=game_uid(terms, group_id, opponent_group) if opponent_group else None,
        **declared_locks(locks))
