"""How the bridge reads the rival's EXACT cell off the wire -- `fresh_argmax` and `rival_cell`.

Under the reference scent model an emission reaches the wire after exactly one decay, so
the sender's current cell reads `emit - decay` (0.9 - 0.1 = 0.8 under the signed terms,
docs/PARAMETERS.md Table 16) and every older cell reads lower. That single number is what
turns a "hidden" position into a public one, and it is the gate between Regime A and B:
a grid whose maximum is below it is stale or foreign and must NOT be read as a position.
"""

from __future__ import annotations

import logging

import pytest

from pursuit.kit.bridge_physics import fresh_argmax, rival_cell

#: 0.9 emitted, one 0.1 decay before transmission (kit/scent.py).
FRESH = 0.8
FRESH_GRID = {(5, 2): 0.8, (5, 3): 0.5, (4, 2): 0.5}
STALE_GRID = {(5, 2): 0.7, (5, 3): 0.4}


def test_a_fresh_grid_peaks_on_the_senders_current_cell() -> None:
    assert fresh_argmax(FRESH_GRID, FRESH) == (5, 2)


def test_rounding_slack_does_not_lose_a_fresh_cell() -> None:
    assert fresh_argmax({(2, 2): 0.7999999}, FRESH) == (2, 2)


def test_a_stale_grid_reads_as_no_position() -> None:
    """One more decay and the maximum is 0.7: the sender did not emit this turn."""
    assert fresh_argmax(STALE_GRID, FRESH) is None


def test_an_empty_grid_reads_as_no_position() -> None:
    assert fresh_argmax({}, FRESH) is None


def test_fresh_argmax_refuses_a_non_positive_fresh_intensity() -> None:
    with pytest.raises(ValueError, match="fresh"):
        fresh_argmax(FRESH_GRID, 0.0)


def test_the_thief_reads_the_cops_claim() -> None:
    """The cop claims its own cell every turn (fact sheet D §3.2); the smell need not be fresh."""
    assert rival_cell("thief", [0, 1], STALE_GRID, FRESH) == (0, 1)


def test_the_thief_falls_back_to_the_cops_fresh_trail_without_a_claim() -> None:
    assert rival_cell("thief", None, FRESH_GRID, FRESH) == (5, 2)


def test_the_thief_has_nothing_without_a_claim_or_a_fresh_trail() -> None:
    assert rival_cell("thief", None, STALE_GRID, FRESH) is None


def test_the_cop_reads_the_thiefs_fresh_trail_and_ignores_any_claim() -> None:
    """Only the police seat claims, so a claim handed to the cop seat is not evidence."""
    assert rival_cell("police", [6, 6], FRESH_GRID, FRESH) == (5, 2)
    assert rival_cell("cop", None, STALE_GRID, FRESH) is None


def test_a_claim_that_disagrees_with_the_trail_is_logged_and_the_claim_wins(caplog) -> None:
    """A cop whose claim and trail differ is lying about one of them; the claim is what
    captures, so it is what the search defends against -- and the evidence is recorded."""
    with caplog.at_level(logging.WARNING, logger="pursuit.kit.bridge_physics"):
        assert rival_cell("thief", [0, 1], FRESH_GRID, FRESH) == (0, 1)
    assert "claims [0, 1]" in caplog.text and "[5, 2]" in caplog.text


def test_an_agreeing_claim_logs_nothing(caplog) -> None:
    with caplog.at_level(logging.WARNING, logger="pursuit.kit.bridge_physics"):
        assert rival_cell("thief", [5, 2], FRESH_GRID, FRESH) == (5, 2)
    assert caplog.text == ""


def test_rival_cell_refuses_a_seat_that_is_not_one() -> None:
    with pytest.raises(ValueError, match="role"):
        rival_cell("referee", None, FRESH_GRID, FRESH)
