"""How one kit sub-game ends, who plays which role, and what a row is worth.

Ported from the interop kit's ``sparring/rules/outcome.py`` (fact sheet D §4-§5) with one
deliberate change: **the kit's module-level ``SCORES`` and ``TIE_SCORE`` literals are gone.**
CLAUDE.md rule 1 forbids a numeric game value anywhere in ``src/``, so the score table is
BUILT from :class:`~pursuit.shared.config.GameParams` -- i.e. from ``config/<role>/game_params.json``,
which cites ``docs/PARAMETERS.md`` -- by :func:`scores_from`, and the series tie award is read
by :func:`tie_score`. The numbers those two return ARE the kit's numbers; ``test_outcome.py``
asserts exactly that against the kit's own transcribed table, so a drift in either direction is
a red test rather than a silent league disagreement.

The only literals here are structural: enum member strings, which are wire values, not
quantities.
"""

from __future__ import annotations

from enum import Enum

from pursuit.shared.config import GameParams

GAME_PARAMS_SOURCE = "game_params.json"


class Role(str, Enum):
    """Which seat we hold in one sub-game. The wire spells these exactly."""

    POLICE = "police"
    THIEF = "thief"

    @property
    def other(self) -> Role:
        return Role.THIEF if self is Role.POLICE else Role.POLICE


class Outcome(str, Enum):
    """How a sub-game ended. ``tie`` is deliberately NOT a member -- see fact sheet D §8-B."""

    CAPTURE = "capture"
    SURVIVAL = "survival"
    TIMEOUT = "timeout"
    TECHNICAL_LOSS = "technical_loss"
    TAMPER_FORFEIT = "tamper_forfeit"


#: Outcomes that zero BOTH sides. Their 0-0 is a sanction, not a tie: the agreed
#: technical-loss row shape pins ``tie: false`` with ``winner_group: null``.
ZEROED = frozenset({Outcome.TIMEOUT, Outcome.TECHNICAL_LOSS, Outcome.TAMPER_FORFEIT})

#: The GameParams attributes this module reads. Named so a missing one fails by name.
SCORE_FIELDS = (
    "score_capture_cop",
    "score_capture_thief",
    "score_survival_cop",
    "score_survival_thief",
    "score_technical_loss_cop",
    "score_technical_loss_thief",
    "score_tie",
)


def _score_field(params: GameParams, name: str) -> int:
    """Read one integer score field off GameParams, or fail loud naming it."""
    value = getattr(params, name, None)
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(
            f"{GAME_PARAMS_SOURCE} score field '{name}' must be int, "
            f"got {type(value).__name__!r}"
        )
    return value


def scores_from(params: GameParams) -> dict[Outcome, tuple[int, int]]:
    """Build the ``(police, thief)`` score table from configured game parameters.

    The three ZEROED outcomes share one configured row -- ``scoring.technical_loss`` -- because
    the book gives timeout, technical loss and tamper forfeit the same sanction and
    ``game_params.json`` carries the pair once. Nothing here is a literal.

    Raises
    ------
    TypeError
        If any required score field is absent from ``params`` or is not an int.
    """
    zeroed = (
        _score_field(params, "score_technical_loss_cop"),
        _score_field(params, "score_technical_loss_thief"),
    )
    return {
        Outcome.CAPTURE: (
            _score_field(params, "score_capture_cop"),
            _score_field(params, "score_capture_thief"),
        ),
        Outcome.SURVIVAL: (
            _score_field(params, "score_survival_cop"),
            _score_field(params, "score_survival_thief"),
        ),
        Outcome.TIMEOUT: zeroed,
        Outcome.TECHNICAL_LOSS: zeroed,
        Outcome.TAMPER_FORFEIT: zeroed,
    }


def tie_score(params: GameParams) -> int:
    """Points added to EACH side when a whole series ends level (kit ``TIE_SCORE``).

    Raises
    ------
    TypeError
        If ``score_tie`` is absent or not an int.
    """
    return _score_field(params, "score_tie")


def score_for(
    scores: dict[Outcome, tuple[int, int]], outcome: Outcome | str, role: Role | str
) -> int:
    """One settled outcome yields both columns; this picks the column for ``role``.

    Raises
    ------
    KeyError
        If ``scores`` carries no row for ``outcome``.
    ValueError
        If ``outcome`` or ``role`` is not a member of its enum.
    """
    key = Outcome(outcome)
    if key not in scores:
        raise KeyError(f"no score row for outcome '{key.value}'")
    police, thief = scores[key]
    return police if Role(role) is Role.POLICE else thief


def is_tie_row(outcome: Outcome | str, score_a: int, score_b: int) -> bool:
    """A row's ``tie`` flag -- never true for a zeroed (sanctioned) sub-game."""
    return Outcome(outcome) not in ZEROED and score_a == score_b


def settled_outcome(
    outcome: Outcome | str, audits_present: bool, audits_passed: bool
) -> tuple[Outcome, bool]:
    """``(final outcome, settled?)`` -- ONE settlement rule, kit ``settled_outcome`` verbatim.

    Audits exchanged and clean -> the played outcome stands; exchanged and failed ->
    ``TAMPER_FORFEIT``, settled; no audit on a zeroed outcome -> settled; no audit on a played
    outcome -> NOT settled, and a series holding one emits no result artifact at all.
    """
    played = Outcome(outcome)
    if audits_present:
        return (played, True) if audits_passed else (Outcome.TAMPER_FORFEIT, True)
    return (played, played in ZEROED)


def role_for(natural: Role | str, n: int) -> Role:
    """Odd sub-games play your natural role; even ones play the opposite.

    Raises
    ------
    TypeError
        If ``n`` is not an int.
    ValueError
        If ``n`` is below the first sub-game, or ``natural`` is not a Role.
    """
    seat = Role(natural)
    if isinstance(n, bool) or not isinstance(n, int):
        raise TypeError(f"sub-game number must be int, got {type(n).__name__!r}")
    if n < 1:
        raise ValueError(f"sub-game numbers start at the first sub-game, got {n}")
    return seat if n % 2 == 1 else seat.other


def natural_role(our_group: str, their_group: str) -> Role:
    """The alphabetically-first group (the ``game_id`` sort) is police in the odd sub-games.

    Raises
    ------
    ValueError
        If either group id is empty, or the two are identical (no order to break).
    TypeError
        If either group id is not a str.
    """
    for label, value in (("our_group", our_group), ("their_group", their_group)):
        if not isinstance(value, str):
            raise TypeError(f"{label} must be str, got {type(value).__name__!r}")
        if not value:
            raise ValueError(f"{label} must be a non-empty group id")
    if our_group == their_group:
        raise ValueError(f"both groups are '{our_group}' -- no alphabetical order to break")
    return Role.POLICE if our_group < their_group else Role.THIEF
