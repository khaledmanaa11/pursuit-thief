"""The outbound half: `build_identity`, `declared_locks`, `our_greeting`, and the guards.

Everything here validates OUR OWN arguments, so every error case is a `TypeError`,
`ValueError` or `KeyError` -- never a `SPAR-N` code. Two of them are worth their lines:

* an UNKNOWN lock key raises instead of shrugging. A mis-spelled family declares nothing,
  and a peer that declares nothing is never refused, so the mistake would be invisible on
  the wire and surface only as an interop result nobody can explain.
* `identity.repos` must name both rule-49 slots (`docs/RULES.md:98`). Nothing in the
  identity block is signed or compared, which is precisely why a missing repository link
  would otherwise ride into the opponent's declaration artifact unnoticed.
"""

from __future__ import annotations

import pytest

from pursuit.kit.canonical import game_uid, terms_signature
from pursuit.kit.config import TERMS_KEYS
from pursuit.kit.negotiate import (
    LOCK_WIRE_KEYS,
    build_identity,
    declared_locks,
    our_greeting,
    require_sub_game,
    require_text,
)
from pursuit.kit.outcome import Role
from tests.unit.kit.negotiate_fixtures import CFG, OPPONENT, OUR_NONCE, greeting, identity, locks

REPOS = {"cop": "https://example.invalid/cop", "thief": "https://example.invalid/thief"}


def test_our_greeting_signs_the_flat_closed_fourteen():
    ours = greeting()
    assert tuple(ours.terms) == TERMS_KEYS
    assert ours.signature == terms_signature(ours.terms, OUR_NONCE)
    assert (ours.group_id, ours.role, ours.sub_game_number) == (CFG.group_id, "police", 1)
    assert ours.info_mode == CFG.info_mode


def test_the_four_lock_hashes_ride_beside_the_terms_never_inside_them():
    ours = greeting()
    for key in LOCK_WIRE_KEYS:
        assert getattr(ours, key) == locks()[key]
        assert key not in ours.terms


def test_first_contact_declares_no_uid_and_the_wire_omits_it():
    wire = greeting().to_wire()
    assert greeting().game_uid is None
    assert "game_uid" not in wire


def test_a_known_opponent_declares_the_derived_uid():
    ours = greeting(opponent=OPPONENT)
    assert ours.game_uid == game_uid(CFG.terms.terms_dict(), CFG.group_id, OPPONENT)
    assert "game_uid" in ours.to_wire()


def test_the_role_may_be_given_as_the_enum_and_is_sent_as_its_wire_value():
    assert greeting(role=Role.THIEF).role == "thief"


@pytest.mark.parametrize(("kwargs", "expected"), [
    ({"role": "cop"}, ValueError),
    ({"n": 0}, ValueError),
    ({"n": True}, TypeError),
    ({"group_id": ""}, ValueError),
    ({"nonce": 32}, TypeError),
    ({"opponent": ""}, ValueError),
])
def test_our_greeting_refuses_an_argument_we_built_wrong(kwargs, expected):
    with pytest.raises(expected):
        greeting(**kwargs)


def test_our_greeting_refuses_a_non_dict_identity():
    with pytest.raises(TypeError, match="identity"):
        our_greeting(CFG, group_id=CFG.group_id, role="police", sub_game_number=1,
                     nonce=OUR_NONCE, locks=locks(), identity=["khaled"])


def test_declared_locks_fills_every_family_absent_ones_as_silence():
    assert declared_locks({}) == dict.fromkeys(LOCK_WIRE_KEYS)
    assert declared_locks(locks()) == locks()


def test_declared_locks_refuses_a_key_that_would_declare_nothing():
    with pytest.raises(KeyError, match="scent_model"):
        declared_locks({"scent_model": "f" * 64})


@pytest.mark.parametrize(("value", "expected"), [
    ({"wire_shape_sha256": 64}, TypeError),
    ("scent_model", TypeError),
])
def test_declared_locks_refuses_an_unusable_declaration(value, expected):
    with pytest.raises(expected):
        declared_locks(value)


def test_build_identity_carries_the_kits_field_set_and_both_repo_slots():
    block = identity()
    assert set(block) == {"group_id", "group_name", "llm_model", "mcp_servers", "members",
                          "repos"}
    assert block["repos"] == REPOS
    assert block["members"] == []


def test_build_identity_keeps_only_the_two_own_team_slots():
    """The opponent's two rule-49 links belong in the declaration artifact, not our greeting."""
    block = build_identity(group_id="g", group_name="n", llm_model="m",
                           repos={**REPOS, "opponent_cop": "https://example.invalid/theirs"},
                           mcp_servers={}, members=["Khaled"])
    assert block["repos"] == REPOS
    assert block["members"] == ["Khaled"]


def test_build_identity_refuses_a_missing_repository_slot():
    with pytest.raises(KeyError, match="thief"):
        build_identity(group_id="g", group_name="n", llm_model="m",
                       repos={"cop": REPOS["cop"]}, mcp_servers={}, members=[])


@pytest.mark.parametrize(("kwargs", "expected"), [
    ({"group_name": ""}, ValueError),
    ({"llm_model": None}, TypeError),
    ({"repos": [("cop", "u")]}, TypeError),
    ({"mcp_servers": "none"}, TypeError),
    ({"members": [7]}, TypeError),
])
def test_build_identity_refuses_an_unusable_field(kwargs, expected):
    fields = {"group_id": "g", "group_name": "n", "llm_model": "m", "repos": REPOS,
              "mcp_servers": {}, "members": []}
    with pytest.raises(expected):
        build_identity(**{**fields, **kwargs})


def test_require_text_returns_the_value_and_names_the_field_it_refuses():
    assert require_text("group_id", "khm-mn17") == "khm-mn17"
    with pytest.raises(ValueError, match="group_id"):
        require_text("group_id", "")


def test_require_sub_game_counts_from_one_and_a_bool_is_not_a_number():
    assert require_sub_game(6) == 6
    with pytest.raises(TypeError, match="sub_game_number"):
        require_sub_game(False)
