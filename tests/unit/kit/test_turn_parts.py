"""The three splits of `turn.py`, each exercised without standing a sub-game up.

`turn_transport` (the outbound half), `turn_adjudicate` (the receiver contract and the
settlement switch) and `turn_terminal` (the last owed message and the audit) are all pure
functions of what is handed to them, which is the whole point of the split: every terminal
condition and every refusal is checkable here, with no transport, no clock and no opponent.

The two that carry the most weight are the pair the reference implementation itself got wrong
once each: an ANSWER and a CONCESSION are both a thief-sent `caught: true` and they audit
differently, and a concession is corroborated against OUR OWN barrier record -- never the
barrier list the thief reports about itself.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from pursuit.kit import turn_adjudicate as adj
from pursuit.kit import turn_terminal as terminal
from pursuit.kit import turn_transport as wire
from pursuit.kit.board import IllegalMove
from pursuit.kit.inbox import Inbox, ProtocolViolation
from pursuit.kit.messages import TurnMessage, WireRefusal
from pursuit.kit.outcome import Outcome, Role
from pursuit.shared.deception_types import Intent
from pursuit.strategy.belief import BeliefMap
from tests.unit.kit.turn_fakes import CFG, TERMS, FakeBrain, FakeHints, patch_plan

CLAIMED = [3, 3]
HEX = "a" * 64
EMPTY_REVEAL = {"sender": "thief", "records": [], "result_claim": "capture"}


def engine(role: Role):
    return wire.build_engine(CFG, role)


def message(**kwargs) -> TurnMessage:
    return TurnMessage(**{"step": 1, "sender": "thief", "commit": HEX, "hint": "", **kwargs})


def test_build_engine_seats_the_role_at_its_signed_start() -> None:
    thief, police = engine(Role.THIEF), engine(Role.POLICE)
    assert thief.position == TERMS.thief_start and police.position == TERMS.cop_start
    assert thief.max_steps == TERMS.max_steps and thief.barriers_max == TERMS.barriers_max
    assert police.trail.model_name == CFG.scent_model


def test_build_engine_refuses_a_seat_that_is_not_a_role() -> None:
    with pytest.raises(ValueError, match="referee"):
        wire.build_engine(CFG, "referee")


def test_choose_action_places_the_barrier_before_the_move() -> None:
    eng = engine(Role.POLICE)
    brain = FakeBrain(Role.POLICE, ["STAY"], {1: (0, 1)})
    assert wire.choose_action(brain, eng, 1, None) == ("STAY", (0, 1), (0, 0))
    assert eng.barriers == {(0, 1)} and brain.calls[0]["legal"][-1] == "STAY"


def test_choose_action_refuses_a_token_the_physics_forbid() -> None:
    with pytest.raises(IllegalMove):
        wire.choose_action(FakeBrain(Role.THIEF, ["MOVE:X"]), engine(Role.THIEF), 1, None)


def test_deception_belief_prefers_the_brains_own_map() -> None:
    own = BeliefMap(TERMS.board_size, "thief")
    assert wire.deception_belief(FakeBrain(Role.POLICE, belief=own), 7, "police") is own
    fallback = wire.deception_belief(FakeBrain(Role.THIEF), TERMS.board_size, "thief")
    assert fallback.role == "cop" and fallback.board_size == TERMS.board_size


def test_deception_belief_refuses_a_seat_that_is_not_a_role() -> None:
    with pytest.raises(ValueError, match="referee"):
        wire.deception_belief(FakeBrain(Role.THIEF), 7, "referee")


async def test_compose_hint_drives_both_calls_from_one_keyword_set(monkeypatch) -> None:
    plan = patch_plan(monkeypatch, Intent.LIE)
    brain, hints = FakeBrain(Role.THIEF), FakeHints("north of the yard")
    wire.choose_action(brain, engine(Role.THIEF), 1, None)
    text, intent = await wire.compose_hint(hints, brain, role="thief", own_cell=(3, 3),
                                           destination=(3, 4), params=object(), board_size=7)
    assert (text, intent) == ("north of the yard", plan.intent.value)
    assert hints.composed[0]["own_cell"] == (3, 3)
    assert hints.composed[0]["destination"] == (3, 4)


def test_plan_intent_refuses_a_bridge_with_no_shared_stream() -> None:
    """Without the shared rng the flag could not be the composed sentence's, and a fabricated
    one is worse than none: it sits inside a commitment the opponent re-hashes."""
    with pytest.raises(TypeError, match="rng"):
        wire.plan_intent(SimpleNamespace(), role="thief", destination=(0, 0), state=None,
                         params=None, belief=None, scent=None, weights=None)


def test_turn_message_emits_explicit_nulls_and_a_fresh_survival_claim() -> None:
    shared = {"commit": HEX, "hint": "", "smell_grid": {}, "timestamp": "t", "survived": True}
    one = wire.turn_message(step=1, role=Role.THIEF, **shared)
    two = wire.turn_message(step=2, role=Role.THIEF, **shared)
    assert one.win_claim == {"type": "survival"} and one.win_claim is not two.win_claim
    assert one.to_wire()["barrier_placed"] is None and one.sender == "thief"


def test_turn_message_refuses_a_seat_that_is_not_a_role() -> None:
    with pytest.raises(ValueError, match="referee"):
        wire.turn_message(step=1, role="referee", commit=HEX, hint="", smell_grid={},
                          timestamp="t")


def test_apply_inbound_notes_an_over_long_hint_once_and_enforces_nothing() -> None:
    """The cap is the SENDER's rule; ending an honest game over prose costs us the game too."""
    raw = message(hint="w " * (TERMS.hint_max_words + 1), timestamp="t").to_wire()
    applied, noted = adj.apply_inbound(Inbox(window=4), engine(Role.POLICE), raw,
                                       hint_max_words=TERMS.hint_max_words, cap_noted=False)
    assert len(applied) == 1 and noted is True


def test_apply_inbound_refuses_a_frame_with_nothing_to_order_it_by() -> None:
    with pytest.raises(ProtocolViolation, match="commit"):
        adj.apply_inbound(Inbox(window=4), engine(Role.POLICE), {"step": 1},
                          hint_max_words=TERMS.hint_max_words, cap_noted=False)


@pytest.mark.parametrize(("kwargs", "answer", "expected"), [
    ({}, {"caught": True}, Outcome.CAPTURE),
    ({"claim_response": {"claim": CLAIMED, "caught": True}}, None, Outcome.CAPTURE),
    ({"win_claim": {"type": "survival"}}, None, Outcome.SURVIVAL),
    ({}, {"caught": False}, None),
    ({}, None, None),
])
def test_the_adjudication_switch(kwargs, answer, expected) -> None:
    verdict = adj.adjudicate(engine(Role.POLICE), Role.POLICE, message(**kwargs), answer,
                             last_claim=CLAIMED, step=1, max_steps=TERMS.max_steps)
    assert verdict.outcome is expected


def test_an_echoed_cell_is_an_answer_and_any_other_cell_is_a_concession() -> None:
    police, thief = engine(Role.POLICE), engine(Role.THIEF)
    echoed = message(claim_response={"claim": CLAIMED, "caught": True})
    other = message(claim_response={"claim": [0, 1], "caught": True})
    kw = {"last_claim": CLAIMED, "step": 1, "max_steps": TERMS.max_steps}
    assert adj.adjudicate(police, Role.POLICE, echoed, None, **kw).answered_at == CLAIMED
    assert adj.adjudicate(police, Role.POLICE, other, None, **kw).conceded["claim"] == [0, 1]
    assert adj.adjudicate(thief, Role.THIEF, other, None, **kw).conceded is None


def test_a_thief_at_the_ceiling_survives_and_a_bad_seat_is_refused() -> None:
    thief = engine(Role.THIEF)
    kw = {"last_claim": None, "step": TERMS.max_steps, "max_steps": TERMS.max_steps}
    assert adj.adjudicate(thief, Role.THIEF, message(), None, **kw).outcome is Outcome.SURVIVAL
    with pytest.raises(ValueError, match="referee"):
        adj.adjudicate(thief, "referee", message(), None, **kw)


def test_a_concession_names_our_own_cell_and_only_the_thief_can_see_one() -> None:
    thief, police = engine(Role.THIEF), engine(Role.POLICE)
    assert terminal.concession_for(thief) is None
    thief.barriers.add(thief.position)
    police.barriers.add(police.position)
    assert terminal.concession_for(thief) == {"claim": [3, 3], "caught": True}
    assert terminal.concession_for(police) is None


def test_owes_final_is_a_concession_an_owed_answer_or_survival() -> None:
    thief = engine(Role.THIEF)
    assert terminal.owes_final(thief, None, None) is False
    assert terminal.owes_final(thief, {"caught": True}, None) is True
    assert terminal.owes_final(thief, None, {"caught": False}) is True
    thief.step = TERMS.survival_threshold
    assert terminal.owes_final(thief, None, None) is True


def test_a_concession_is_corroborated_against_our_own_barrier_record() -> None:
    police = engine(Role.POLICE)
    police.barriers.add((3, 3))
    result = terminal.verify_reveal(EMPTY_REVEAL, police, TERMS, played={},
                                    concession={"claim": CLAIMED, "caught": True},
                                    answered_at=None)
    assert result.passed
    bare = terminal.verify_reveal(EMPTY_REVEAL, engine(Role.POLICE), TERMS, played={},
                                  concession={"claim": CLAIMED, "caught": True},
                                  answered_at=None)
    assert not bare.passed and "neither on one of our barriers" in bare.detail


def test_verify_reveal_refuses_a_payload_that_is_not_an_audit() -> None:
    with pytest.raises(WireRefusal, match="records"):
        terminal.verify_reveal({"sender": "thief", "result_claim": "capture"},
                               engine(Role.POLICE), TERMS, played={}, concession=None,
                               answered_at=None)
