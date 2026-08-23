"""Which barrier count reaches the search -- the seat-dependent seam in `choose_action`.

Split from `test_turn_parts.py` at the Segal Table 5 150-code-line ceiling.

`GameState.barriers_placed` is defined as the count of barriers placed BY THE COP
(`shared/state.py:26-28`), whichever seat is reading it, and that is the quantity the
arena measured these brains against (`training/kit_policies.py:125` builds it as
`quota - barriers_left`). On the wire our engine keeps two counters -- `barriers_placed`
for our own placements and `opponent_barriers` for the rival's -- and only the police
seat's own counter answers the question.

The thief never places (`place_own_barrier` refuses for it), so a thief that passed its
own counter would report 0 for the whole game: its search would believe the cop still
held every barrier in the quota, from step 1 to the ceiling. Nothing raises, nothing is
logged, and both peers' physics still agree -- the only symptom is that the played policy
is not the measured one, which is the divergence `bridge_actions` was written to count.
"""

from __future__ import annotations

from pursuit.kit import turn_transport as wire
from pursuit.kit.outcome import Role
from tests.unit.kit.turn_fakes import CFG, FakeBrain


def engine(role: Role):
    return wire.build_engine(CFG, role)


def test_the_thief_searches_on_the_cops_barrier_count_not_its_own() -> None:
    eng = engine(Role.THIEF)
    for cell in ((0, 1), (1, 0), (1, 2)):
        eng.observe_barrier(list(cell))
    assert (eng.barriers_placed, eng.opponent_barriers) == (0, 3)
    brain = FakeBrain(Role.THIEF, ["STAY"])
    wire.choose_action(brain, eng, 1, None)
    assert wire.cop_barriers(eng) == 3
    assert brain.last_state.barriers_placed == 3


def test_the_cop_searches_on_its_own_barrier_count() -> None:
    eng = engine(Role.POLICE)
    brain = FakeBrain(Role.POLICE, ["STAY"], {1: (0, 1)})
    wire.choose_action(brain, eng, 1, None)
    assert brain.last_state.barriers_placed == 0  # counted BEFORE this turn's placement
    assert wire.cop_barriers(eng) == 1


def test_an_untouched_board_reports_no_barriers_in_either_seat() -> None:
    """The control: without this, both cases above pass on a function that always
    returned the same counter."""
    assert wire.cop_barriers(engine(Role.THIEF)) == 0
    assert wire.cop_barriers(engine(Role.POLICE)) == 0
