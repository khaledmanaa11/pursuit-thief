"""What the evaluation says when the search's horizon runs out -- and its ordering promises.

Two families of claim, and the search depends on both:

* **the terminal magnitudes are ORDERING DEVICES.** A capture is worth less than any finite
  feature sum, a survival more, and the step is folded in with the sign that makes a search
  prefer a LATER capture to an earlier one and an EARLIER survival to a later one. Get the sign
  of `pos.step` wrong and the cop starts dawdling while the thief hurries into a wall.
* **the live number is about ROOM, not distance.** A single cop never corners a perfect evader
  on an open grid, so the cop's only road to a capture is structural. The tests below therefore
  pin the three structural terms directly: a thief the cop cannot reach AT ALL outscores a
  reachable one on the same two cells, more exits score higher, and a deeper ring scores higher.

The exit and ring claims are made with the other weights zeroed. That is not a weaker test but
a sharper one: it asserts the TERM, not the accident of one hand-set prior out-shouting another.
"""

from __future__ import annotations

import math

import pytest

from pursuit.strategy.kitvalue import (
    TERMINAL,
    EvalWeights,
    evaluate,
    features,
    ring,
    terminal_value,
)
from tests.unit.strategy.kit_positions import CENTRE, CORNER, QUOTA, RULES, SIZE, position

FAR = (6, 6)

#: A corner pocket the cop can never enter: the 2x2 block around (0,0) walled off.
SEALING_WALLS = frozenset({(0, 2), (1, 2), (2, 2), (2, 1), (2, 0)})


def _only(**live) -> EvalWeights:
    """Weights with every live term zeroed except the ones named."""
    zeroed = {"distance": 0.0, "territory": 0.0, "cop_territory": 0.0, "exits": 0.0,
              "ring": 0.0, "cycles": 0.0, "sealed_off": 0.0, "region": 0.0}
    return EvalWeights(**{**zeroed, **live})


def test_terminal_value_is_none_while_the_game_is_still_being_played() -> None:
    assert terminal_value(position()) is None


def test_a_capture_is_worth_less_than_anything_and_a_later_one_less_bad() -> None:
    early = terminal_value(position(captured=True, step=2))
    late = terminal_value(position(captured=True, step=10))
    assert early < late < -TERMINAL + RULES.max_steps + 1
    assert early < evaluate(position(), RULES)


def test_a_survival_is_worth_more_than_anything_and_an_earlier_one_more() -> None:
    early = terminal_value(position(survived=True, step=20))
    late = terminal_value(position(survived=True, step=35))
    assert early > late > TERMINAL - RULES.max_steps - 1
    assert late > evaluate(position(), RULES)


def test_evaluate_reads_the_terminal_magnitude_before_any_feature() -> None:
    ended = position(captured=True, step=7)
    assert evaluate(ended, RULES) == terminal_value(ended)


def test_ring_is_zero_on_an_edge_and_three_at_the_centre_of_a_7x7_board() -> None:
    assert ring((0, 3), SIZE) == 0
    assert ring(CORNER, SIZE) == 0
    assert ring((1, 1), SIZE) == 1
    assert ring(CENTRE, SIZE) == 3


def test_ring_refuses_a_cell_that_is_not_a_row_and_a_column() -> None:
    with pytest.raises(ValueError, match="unpack"):
        ring((1, 2, 3), SIZE)


def test_features_reports_the_seven_quantities_evaluate_combines() -> None:
    f = features(position(thief=CENTRE, cop=CORNER), RULES)
    assert sorted(f) == ["cop_territory", "cycles", "distance", "exits", "region", "ring",
                         "territory"]
    assert f["distance"] == 6 and f["exits"] == 4 and f["ring"] == 3
    assert f["region"] == SIZE * SIZE


def test_evaluate_returns_a_finite_number_on_a_live_position() -> None:
    value = evaluate(position(thief=CENTRE, cop=CORNER), RULES)
    assert isinstance(value, float) and math.isfinite(value)
    assert abs(value) < TERMINAL


def test_a_thief_the_cop_cannot_reach_has_no_distance_and_takes_the_sealed_branch() -> None:
    """The degenerate case: BFS never arrives, so `features["distance"]` is None."""
    sealed = position(thief=CORNER, cop=FAR, barriers=SEALING_WALLS,
                      barriers_left=QUOTA - len(SEALING_WALLS))
    f = features(sealed, RULES)
    assert f["distance"] is None
    assert f["region"] == 4 and f["exits"] == 2
    assert evaluate(sealed, RULES) == pytest.approx(
        EvalWeights().sealed_off + EvalWeights().region * 4 + EvalWeights().exits * 2)


def test_a_sealed_off_thief_outscores_a_reachable_one_on_the_same_two_cells() -> None:
    reachable = position(thief=CORNER, cop=FAR)
    sealed = position(thief=CORNER, cop=FAR, barriers=SEALING_WALLS,
                      barriers_left=QUOTA - len(SEALING_WALLS))
    assert evaluate(sealed, RULES) > evaluate(reachable, RULES)


def test_more_exits_from_the_thiefs_own_cell_raise_its_value() -> None:
    weights = _only(exits=EvalWeights().exits)
    centre, edge = position(thief=CENTRE, cop=FAR), position(thief=(0, 3), cop=FAR)
    assert evaluate(centre, RULES, weights) > evaluate(edge, RULES, weights) > 0


def test_a_deeper_ring_of_board_raises_the_thiefs_value() -> None:
    weights = _only(ring=EvalWeights().ring)
    centre, edge = position(thief=CENTRE, cop=FAR), position(thief=(0, 3), cop=FAR)
    assert evaluate(centre, RULES, weights) == 3.0
    assert evaluate(edge, RULES, weights) == 0.0
