"""Greeting builders shared by the three `negotiate` test modules.

Not a `test_*.py` module on purpose (the `gateway_fixtures.py` / `kit_config_fixtures.py`
precedent): pytest never collects it, so one copy of the setup serves
`test_negotiate.py`, `test_negotiate_greeting.py` and `test_negotiate_refusals.py`.

The shipped `config/police/` tree is READ, never written -- these tests mutate wire dicts,
never config files, so there is nothing to copy into `tmp_path`. Reading the real file is
also the point: a greeting built from a kit.json that stopped matching its loader is
exactly the failure that must go red here rather than at a league handshake.
"""

from __future__ import annotations

from pathlib import Path

from pursuit.kit.config import load_kit_config
from pursuit.kit.locks import our_locks
from pursuit.kit.messages import Negotiation
from pursuit.kit.negotiate import build_identity, our_greeting

REPO_ROOT = Path(__file__).resolve().parents[3]
CONFIG_DIR = REPO_ROOT / "config" / "police"
CFG = load_kit_config(CONFIG_DIR)

#: An opponent id that sorts AFTER ours, so `natural_role` gives us the police seat and
#: `game_id` is unambiguous about which name comes first.
OPPONENT = "zz-opponent"
SMELL_BINDING = "none"
OUR_NONCE = "0" * 32
THEIR_NONCE = "1" * 32
#: Sentinel for `peer_wire`: this key is DELETED rather than overridden.
DELETE = object()


def locks() -> dict:
    """The four `<family>_sha256` extras this peer declares, from the shipped config."""
    return our_locks(CFG.scent_model, CFG.wire_shape, CFG.info_mode, SMELL_BINDING)


def identity(group_id: str = CFG.group_id) -> dict:
    """An identity block with both rule-49 own-team repository slots filled."""
    return build_identity(
        group_id=group_id, group_name=CFG.group_name, llm_model="template-fallback",
        repos={"cop": "https://example.invalid/cop", "thief": "https://example.invalid/thief"},
        mcp_servers={}, members=[])


def greeting(*, group_id: str = CFG.group_id, role: str = "police", n: int = 1,
             nonce: str = OUR_NONCE, opponent: str | None = None) -> Negotiation:
    """One signed greeting. Defaults are OUR police seat on sub-game 1."""
    return our_greeting(CFG, group_id=group_id, role=role, sub_game_number=n, nonce=nonce,
                        locks=locks(), identity=identity(group_id), opponent_group=opponent)


def peer_greeting(**kwargs) -> Negotiation:
    """The complementary greeting: the opponent's thief seat, same sub-game."""
    kwargs.setdefault("group_id", OPPONENT)
    kwargs.setdefault("role", "thief")
    kwargs.setdefault("nonce", THEIR_NONCE)
    return greeting(**kwargs)


def peer_wire(_greeting: Negotiation | None = None, **overrides) -> dict:
    """The peer's wire dict with *overrides* applied; a `DELETE` value drops the key."""
    wire = (_greeting or peer_greeting()).to_wire()
    for key, value in overrides.items():
        if value is DELETE:
            wire.pop(key, None)
        else:
            wire[key] = value
    return wire
