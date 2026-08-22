"""Builders shared by the sealed-record and audit tests (house pattern: ``locks_vectors.py``).

Every chain here is sealed with a COUNTING nonce source, never ``secrets``: an audit test that
depended on real entropy could not assert a commit, and the production default is covered once,
on its own, in ``test_records.py``.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from pursuit.kit.board import MOVE_DELTA, STAY, Board
from pursuit.kit.engine_terminal import state_string
from pursuit.kit.outcome import Role
from pursuit.kit.records import COMMIT, MOVED, PAYLOAD, Sealer, turn_payload

#: The signed terms of a league game (config/<role>/game_params.json, docs/PARAMETERS.md).
BOARD_SIZE = 7
BARRIERS_MAX = 14
MAX_STEPS = 35

Cell = tuple[int, int]


def counting_nonces() -> Callable[[], str]:
    """A deterministic 32-hex nonce source, in the wire's own format."""
    counter = iter(range(1, 10_000))
    return lambda: f"{next(counter):032x}"


def token_between(prev: Cell | None, cur: Cell) -> str:
    """The wire token whose displacement takes *prev* to *cur*; STAY when there is no such one."""
    if prev is None:
        return STAY
    delta = (cur[0] - prev[0], cur[1] - prev[1])
    for token, step in MOVE_DELTA.items():
        if step == delta:
            return token
    return STAY


def sealed_chain(positions: Sequence[Cell], *, role: Role = Role.THIEF, sub_game: int = 1,
                 moves: Sequence[str] | None = None,
                 verdicts: Sequence[str] | None = None) -> Sealer:
    """A sealed chain walking *positions*, one nine-key record per step, numbered from 1."""
    sealer = Sealer(new_nonce=counting_nonces())
    prev: Cell | None = None
    for index, position in enumerate(positions):
        cell = (int(position[0]), int(position[1]))
        sealer.seal(turn_payload(
            step=index + 1, role=role, sub_game=sub_game,
            state=state_string(Board(BOARD_SIZE), cell, set()), position=cell,
            move=moves[index] if moves else token_between(prev, cell),
            intent="truth", hint=f"step {index + 1}",
            verdict=verdicts[index] if verdicts else MOVED))
        prev = cell
    return sealer


def played_from(sealer: Sealer) -> dict[int, str]:
    """The step -> commit map the binding layer compares a reveal against."""
    return {record[PAYLOAD]["step"]: record[COMMIT] for record in sealer.records}
