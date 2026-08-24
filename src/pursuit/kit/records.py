"""Sealing our half-turns: the record chain the opponent re-hashes at the audit (kit SPEC §3).

A port of the sealing half of the kit's ``sparring/turnloop.py`` -- ``_seal``, ``seal_step_zero``
and the nine-key turn payload -- with the ONE change fact sheet A §4.3 demands. The kit's peer
draws every nonce from a seeded ``random.Random`` so that self-play reproduces byte for byte,
and its own docstring's claim that "``cli serve`` uses random nonces" is not true of that tree
(``secrets`` appears nowhere under ``sparring/``). A predictable nonce makes the commitment hide
nothing -- an opponent who can guess it recovers the sealed move before we reveal it -- so
:class:`Sealer` defaults to :func:`pursuit.kit.canonical.new_nonce` (``secrets.token_hex(16)``)
and only lets a TEST inject a deterministic source.

Nothing here decides anything. Every value is computed by somebody else -- the engine's
``state_string``, the strategy's move token, the language layer's hint -- and sealing is pure
bookkeeping over it. That separation is what keeps rule 25 (the algorithm moves, never the LLM)
visible in the file layout.
"""

from __future__ import annotations

from collections.abc import Callable

from pursuit.kit import canonical
from pursuit.kit.board import MOVE_DELTA
from pursuit.kit.outcome import Role
from pursuit.kit.records_spec import checked_spec, hardware_spec

#: The three keys of a revealed record -- the envelope ``audit_records`` reads back.
PAYLOAD = "payload"
NONCE = "nonce"
COMMIT = "commit"

#: ``verdict`` values, the kit's own spelling. ``settled`` marks the terminal STAY record only.
MOVED = "moved"
PLACED_BARRIER = "placed_barrier"
SETTLED = "settled"
VERDICTS = frozenset({MOVED, PLACED_BARRIER, SETTLED})

#: ``type`` of the step-0 declaration record. Sealed into our chain, never sent as a turn:
#: there is no step-0 tool and no step-0 message; it is disclosed inside ``submit_audit``.
STEP_ZERO_TYPE = "system_spec"

__all__ = ["Sealer", "hardware_spec", "step_zero_payload", "turn_payload"]


class Sealer:
    """The append-only sealed-record chain of ONE sub-game. Fresh per sub-game, never reused.

    A nonce stream that carried across sub-games would let an opponent who broke one record
    predict the next; the kit says as much ("new engine, new trail, new inbox, new nonce
    stream"), and the cheapest way to guarantee it is a new :class:`Sealer` each time.
    """

    def __init__(self, *, new_nonce: Callable[[], str] | None = None) -> None:
        self.records: list[dict] = []
        self.new_nonce: Callable[[], str] = new_nonce or canonical.new_nonce

    def seal(self, payload: dict) -> dict:
        """Draw a fresh nonce, commit to *payload*, append the record and return it.

        Only the returned ``commit`` crosses the wire during play. The payload and the nonce are
        withheld until ``submit_audit``, where the opponent re-hashes both with its own
        serializer -- which is why the canonical form, not this function, is the interop risk.

        Raises
        ------
        TypeError
            If *payload* is not a dict. A list or a string is legal JSON and would seal happily,
            producing a chain whose records carry no ``step`` for either side's audit to bind.
        """
        if not isinstance(payload, dict):
            raise TypeError(f"payload must be a dict, got {type(payload).__name__}")
        nonce = self.new_nonce()
        record = {PAYLOAD: payload, NONCE: nonce, COMMIT: canonical.commit(payload, nonce)}
        self.records.append(record)
        return record

    @property
    def final_commit(self) -> str:
        """The most recent commit, or ``""`` before anything is sealed (the kit's own default)."""
        return self.records[-1][COMMIT] if self.records else ""


def step_zero_payload(*, sub_game_number: int, group_name: str, model: str, code_version: str,
                      num_games_declared: int, github_commit: str, spec: dict) -> dict:
    """The signed declaration sealed before the first move (kit ``seal_step_zero``; rules 24/53).

    Nine keys: the reference's narrow eight plus ``github_commit``. Rule 53 (``docs/RULES.md``
    line 102, book ch.5) says the commit the game ran on is recorded IN THE STEP-0 DECLARATION,
    and book §5.5 lists it in the field set beside the LLM name, code version, team code and
    games-played count. Writing it only to the sub-game summary -- which is what this function
    did until an opponent's reader refused our report over it -- satisfies our own reporting and
    not the rule, so it is sealed here, inside the committed preimage, where a peer reading
    ``records[0].payload`` finds it.

    ``num_games_declared`` is rule-38 territory and is therefore REQUIRED and never defaulted:
    a ``None`` arriving from an unconfigured ``kit.json`` must stop the run with the human
    runbook named, not be quietly sealed as a zero that misreports our league history.

    Raises
    ------
    TypeError
        If ``num_games_declared`` is not an int (``bool`` included), or ``spec`` is not a dict.
    ValueError
        If ``num_games_declared`` is negative.
    KeyError
        If ``spec`` is missing one of the six kit keys.
    """
    if isinstance(num_games_declared, bool) or not isinstance(num_games_declared, int):
        raise TypeError("num_games_declared is required and never defaulted (rule 38); got "
                        f"{num_games_declared!r}")
    if num_games_declared < 0:
        raise ValueError(f"num_games_declared must not be negative, got {num_games_declared}")
    return {
        "step": 0,
        "type": STEP_ZERO_TYPE,
        "sub_game_number": int(sub_game_number),
        "group_name": str(group_name),
        "model": str(model),
        "code_version": str(code_version),
        "num_games_declared": num_games_declared,
        "github_commit": str(github_commit),
        "spec": checked_spec(spec),
    }


def turn_payload(*, step: int, role: Role | str, sub_game: int, state: str,
                 position: object, move: str, intent: str, hint: str, verdict: str) -> dict:
    """The nine-key sealed payload of one own half-turn (fact sheet D §2.3).

    The key SET is what matters -- the canonical form sorts them -- together with the value
    spellings: ``state`` carries Python's list repr including the space after the comma
    (``grid=7x7;self=[2, 4];barriers=[[1, 1]]``), ``move`` is one of the five wire tokens, and
    ``position`` is a two-element ``[row, col]`` list, never a tuple (which JSON would render as
    an array anyway but which no other peer can round-trip).

    Raises
    ------
    ValueError
        For an unknown role, move token or verdict. The opponent's physics layer would flag any
        of the three, and a payload we would not accept ourselves must never leave this process.
    IndexError, TypeError
        If ``position`` is not a pair of numbers.
    """
    if move not in MOVE_DELTA:
        raise ValueError(f"move {move!r} is not a wire token; legal: {sorted(MOVE_DELTA)}")
    if verdict not in VERDICTS:
        raise ValueError(f"verdict {verdict!r} is not one of {sorted(VERDICTS)}")
    return {
        "step": int(step),
        "role": Role(role).value,
        "sub_game": int(sub_game),
        "state": str(state),
        "position": [int(position[0]), int(position[1])],  # type: ignore[index]
        "move": move,
        "intent": str(intent),
        "hint": str(hint),
        "verdict": verdict,
    }
