"""kit.json's vocabulary: the signed key set, and the two typed sub-blocks.

The values below are literals, not the shipped file: this module exercises
the DATACLASSES, and reading real numbers in would make it fail whenever a
negotiable term changed. `test_config.py` is where the shipped file is
checked against its loader.
"""

from __future__ import annotations

import json

import pytest

from pursuit.kit.config import DEADLINE_FIELDS, TERMS_KEYS, KitBudgets, KitGateway, KitTerms

TERMS = KitTerms(
    board_size=7, smell_grid_size=5, decay_per_step=0.1, emit_intensity=0.9,
    min_center_intensity=0.5, max_steps=35, survival_threshold=35, barriers_max=14,
    setting="New York", hint_max_words=15, axis_origin_corner="top-left",
    axis_start_index=0, thief_start=(3, 3), cop_start=(0, 0), num_games=6,
)
BUDGETS = KitBudgets(
    turn_timeout=180.0, watchdog_timeout=60.0, poll_interval=0.5, connect_timeout=30.0,
    inbound_buffer_limit=4, audit_wait=180.0, negotiation_wait=180.0,
)
GATEWAY = KitGateway(
    public_port=8001,
    police_url="http://127.0.0.1:8011/mcp",
    thief_url="http://127.0.0.1:8012/mcp",
)


def test_terms_dict_emits_the_signed_keys_in_the_kits_own_order() -> None:
    """Key ORDER is for humans (canonical JSON re-sorts before hashing), but a
    reordered tuple is the visible symptom of a changed key SET, which is not."""
    assert tuple(TERMS.terms_dict()) == TERMS_KEYS
    assert len(TERMS_KEYS) == 14


def test_terms_dict_omits_survival_threshold() -> None:
    """It is in the App. F binding table and NOT in the signature (kit
    sparring/config.py:37 versus :48-50). Adding it here would change every
    terms hash this project produces."""
    assert "survival_threshold" not in TERMS.terms_dict()
    assert TERMS.survival_threshold == 35


def test_terms_dict_renders_coordinates_as_json_lists() -> None:
    """A tuple serialises as `(3, 3)` under some writers and `[3, 3]` under
    others; the two canonicalise differently and therefore sign differently."""
    signed = TERMS.terms_dict()
    assert signed["thief_start"] == [3, 3]
    assert signed["cop_start"] == [0, 0]
    assert isinstance(signed["thief_start"], list)
    assert '"thief_start":[3,3]' in json.dumps(signed, separators=(",", ":"))


def test_terms_dict_is_a_fresh_mapping_each_call() -> None:
    first = TERMS.terms_dict()
    first["board_size"] = 99
    assert TERMS.terms_dict()["board_size"] == 7


def test_kit_terms_is_frozen() -> None:
    with pytest.raises(AttributeError):
        TERMS.board_size = 8


def test_deadline_fields_are_exactly_what_the_kits_budgets_declares() -> None:
    """These five may be splatted into a `Budgets`-shaped constructor; the two
    waits `KitBudgets` adds may not, and are absent here on purpose."""
    fields = BUDGETS.deadline_fields()
    assert tuple(fields) == DEADLINE_FIELDS
    assert fields["turn_timeout"] == 180.0
    assert "audit_wait" not in fields


def test_kit_budgets_is_frozen() -> None:
    with pytest.raises(AttributeError):
        BUDGETS.turn_timeout = 30.0


def test_url_for_knows_both_seats() -> None:
    assert GATEWAY.url_for("police") == GATEWAY.police_url
    assert GATEWAY.url_for("thief") == GATEWAY.thief_url


def test_url_for_refuses_anything_else() -> None:
    """A mistyped seat must not quietly become the opponent's process."""
    with pytest.raises(ValueError, match="cop"):
        GATEWAY.url_for("cop")


def test_the_gateway_is_one_public_port_over_two_loopback_processes() -> None:
    assert GATEWAY.police_url.startswith("http://127.0.0.1:")
    assert GATEWAY.thief_url.startswith("http://127.0.0.1:")
    assert str(GATEWAY.public_port) not in GATEWAY.police_url
