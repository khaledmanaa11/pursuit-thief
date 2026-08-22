"""`Budgets` -- loaded from config, never defaulted, and refused when it would kill us.

The values used here are the kit's own documented figures (turn_timeout 180, poll_interval
0.5, reorder window 4), written as literals in the TEST because this file exercises the
LOADER. Reading them from the shipped `kit.json` would make the suite pass or fail for
reasons that have nothing to do with the reconciliation rules.
"""

from __future__ import annotations

import pytest

from pursuit.kit.budgets import KIT_BUDGETS_SOURCE, BudgetError, Budgets

GOOD = {
    "turn_timeout": 180.0,
    "poll_interval": 0.5,
    "inbound_buffer_limit": 4,
    "audit_timeout": 180.0,
    "negotiation_timeout": 180.0,
}


def test_from_mapping_reads_every_leaf() -> None:
    budgets = Budgets.from_mapping(GOOD)
    assert budgets.turn_timeout == 180.0
    assert budgets.poll_interval == 0.5
    assert budgets.inbound_buffer_limit == 4
    assert budgets.audit_timeout == 180.0
    assert budgets.negotiation_timeout == 180.0


def test_budgets_are_frozen() -> None:
    with pytest.raises(AttributeError):
        Budgets.from_mapping(GOOD).turn_timeout = 30.0


@pytest.mark.parametrize("missing", sorted(GOOD))
def test_a_missing_leaf_is_a_keyerror_naming_the_key(missing: str) -> None:
    """No leaf has a default; the 180 s leniency must be a config choice, not a fallback."""
    data = {k: v for k, v in GOOD.items() if k != missing}
    with pytest.raises(KeyError) as excinfo:
        Budgets.from_mapping(data)
    assert missing in str(excinfo.value)
    assert KIT_BUDGETS_SOURCE in str(excinfo.value)


def test_the_kit_spelling_of_the_two_waits_is_accepted() -> None:
    """`config/<role>/kit.json` follows the kit and calls these a wait, not a timeout."""
    data = {k: v for k, v in GOOD.items()
            if k not in ("audit_timeout", "negotiation_timeout")}
    budgets = Budgets.from_mapping({**data, "audit_wait": 180.0, "negotiation_wait": 175.0})
    assert budgets.audit_timeout == 180.0
    assert budgets.negotiation_timeout == 175.0


def test_unknown_leaves_are_ignored() -> None:
    """The shipped file also carries watchdog/connect budgets this project does not use."""
    extra = {**GOOD, "watchdog_timeout": 60.0, "connect_timeout": 30.0}
    assert Budgets.from_mapping(extra).turn_timeout == 180.0


def test_a_wrongly_typed_leaf_is_a_typeerror() -> None:
    with pytest.raises(TypeError, match="turn_timeout"):
        Budgets.from_mapping({**GOOD, "turn_timeout": "180"})


def test_a_float_reorder_window_is_a_typeerror() -> None:
    """A window is a count of buffered steps; 4.0 is a configuration mistake, not a value."""
    with pytest.raises(TypeError, match="inbound_buffer_limit"):
        Budgets.from_mapping({**GOOD, "inbound_buffer_limit": 4.0})


def test_the_source_name_in_errors_is_overridable() -> None:
    with pytest.raises(KeyError, match="config/police/kit.json"):
        Budgets.from_mapping({}, source="config/police/kit.json")


@pytest.mark.parametrize("field", sorted(set(GOOD) - {"inbound_buffer_limit"}))
def test_a_non_positive_budget_is_refused(field: str) -> None:
    with pytest.raises(BudgetError, match=f"{field} must be > 0"):
        Budgets.from_mapping({**GOOD, field: 0.0})


def test_a_poll_that_can_outlast_the_turn_budget_is_refused() -> None:
    """An idle loop beats once per poll, so it would give up on a message still in flight."""
    with pytest.raises(BudgetError, match="poll_interval"):
        Budgets.from_mapping({**GOOD, "poll_interval": 180.0})


def test_a_zero_reorder_window_is_refused() -> None:
    """Zero tolerance is not a tightening; it is a self-inflicted technical loss."""
    with pytest.raises(BudgetError, match="inbound_buffer_limit"):
        Budgets.from_mapping({**GOOD, "inbound_buffer_limit": 0})


def test_every_violation_is_reported_at_once() -> None:
    """A configuration is fixed in one pass or not at all."""
    with pytest.raises(BudgetError) as excinfo:
        Budgets.from_mapping({**GOOD, "poll_interval": 200.0, "inbound_buffer_limit": 0,
                              "audit_timeout": -1.0})
    message = str(excinfo.value)
    assert "audit_timeout" in message
    assert "poll_interval" in message
    assert "inbound_buffer_limit" in message
