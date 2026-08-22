"""The settling ``caught: true``, corroborated against the evidence.

Two lies live here and they are not symmetric. A false CONCESSION is worth +5 to the thief over
the zeroed row it replaces, so the thief alone profits. A false ANSWER is worth +5 to the thief
AND +20 to us, so BOTH peers profit and neither can be left to catch it -- which is why the
answer half is checked structurally even though we are the ones it pays.

And both must degrade rather than accuse: a reveal that seals action and state without positions
is a legal schema one real league team ships, not an offence.
"""

from __future__ import annotations

from pursuit.kit.audit import audit_records
from pursuit.kit.audit_capture import NO_POSITIONS_ANSWER, NO_POSITIONS_CONCESSION
from pursuit.kit.records import MOVED, Sealer
from tests.unit.kit.records_fixtures import (
    BARRIERS_MAX,
    BOARD_SIZE,
    MAX_STEPS,
    counting_nonces,
    sealed_chain,
)

ARMED = {"board_size": BOARD_SIZE, "barriers_max": BARRIERS_MAX, "max_steps": MAX_STEPS}
WALK = [(3, 3), (3, 4)]
CAUGHT_AT = [3, 4]

#: The corner (0, 0) has only two orthogonal neighbours, so two barriers box a thief in there.
CORNER_WALK = [(0, 1), (0, 0)]
CORNER_BARRIERS = [[0, 1], [1, 0]]


def positionless_chain() -> list[dict]:
    """The action-and-state-only schema: legal, and uncheckable for anything about a trail."""
    sealer = Sealer(new_nonce=counting_nonces())
    for step in (1, 2):
        sealer.seal({"step": step, "state": "grid=7x7;self=[?, ?]", "move": "E",
                     "verdict": MOVED})
    return sealer.records


def audit(records, **kwargs):
    return audit_records(records, **ARMED, **kwargs)


def test_a_concession_on_one_of_our_own_barriers_is_corroborated() -> None:
    result = audit(sealed_chain(WALK).records,
                   concession={"claim": CAUGHT_AT, "caught": True},
                   own_barriers=[CAUGHT_AT, [6, 6]])
    assert result.passed and result.detail == ""


def test_a_concession_by_being_boxed_into_a_corner_is_corroborated() -> None:
    result = audit(sealed_chain(CORNER_WALK).records,
                   concession={"claim": [0, 0], "caught": True}, own_barriers=CORNER_BARRIERS)
    assert result.passed


def test_a_concession_at_a_cell_none_of_our_barriers_touch_fails() -> None:
    result = audit(sealed_chain(WALK).records,
                   concession={"claim": CAUGHT_AT, "caught": True}, own_barriers=[[6, 6]])
    assert not result.passed and result.failed_steps == [2]
    assert "neither on one of our barriers nor boxed in by them" in result.detail
    assert "settles like a false survival claim" in result.detail


def test_a_concession_whose_trail_ends_somewhere_else_fails() -> None:
    result = audit(sealed_chain(WALK).records,
                   concession={"claim": [0, 0], "caught": True},
                   own_barriers=[[0, 0], [0, 1], [1, 0]])
    assert not result.passed
    assert "the revealed trail ends at [3, 4], not [0, 0]" in result.detail


def test_a_concession_that_does_not_even_name_a_cell_fails() -> None:
    result = audit(sealed_chain(WALK).records, concession={"caught": True}, own_barriers=[])
    assert not result.passed
    assert "is not a cell" in result.detail


def test_a_concession_we_never_settled_on_is_not_checked_at_all() -> None:
    assert audit(sealed_chain(WALK).records, concession=None, own_barriers=[]).passed


def test_an_answer_at_the_cell_the_trail_ends_on_is_corroborated() -> None:
    assert audit(sealed_chain(WALK).records, answered_at=CAUGHT_AT).passed


def test_an_answer_the_thiefs_own_reveal_contradicts_fails() -> None:
    """The lie both peers profit from: it pays the thief 5 and us 20."""
    result = audit(sealed_chain(WALK).records, answered_at=[0, 0])
    assert not result.passed and result.failed_steps == [2]
    assert "the revealed trail ends at [3, 4]" in result.detail
    assert "pays both sides" in result.detail


def test_an_answer_has_no_barrier_half_so_our_barriers_do_not_matter() -> None:
    assert audit(sealed_chain(WALK).records, answered_at=CAUGHT_AT, own_barriers=[]).passed


def test_a_reveal_with_no_positions_degrades_the_concession_to_a_note() -> None:
    result = audit(positionless_chain(), concession={"claim": CAUGHT_AT, "caught": True},
                   own_barriers=[CAUGHT_AT])
    assert result.passed and result.detail == ""
    failing = audit(positionless_chain(), concession={"claim": CAUGHT_AT, "caught": True},
                    own_barriers=[])
    assert not failing.passed
    assert NO_POSITIONS_CONCESSION in failing.detail
    assert "the revealed trail ends at" not in failing.detail


def test_a_reveal_with_no_positions_degrades_the_answer_to_a_note() -> None:
    result = audit(positionless_chain(), answered_at=[0, 0])
    assert result.passed
    chain = positionless_chain()
    chain[0]["nonce"] = "f" * 32
    assert NO_POSITIONS_ANSWER in audit(chain, answered_at=[0, 0]).detail
