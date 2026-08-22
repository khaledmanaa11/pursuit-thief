"""The verdict accumulator every bundle check writes into.

`tools/check_artifacts.py` prints one PASS/FAIL line per check and exits on the
count of failures. A library cannot print, and a library that raised on the
first failure would tell a team about one broken thing at a time on the
afternoon it has to report -- so the checks collect instead, and
`validate_bundle` hands back every line at once.

A FAILURE LINE IS THE WHOLE OUTPUT, so each one names the file or the field it
is about and what it expected. "result: totals are the sum of the sub-game
scores" with the two tables beside it is actionable; "invalid bundle" is not.

Nothing here raises on a malformed value. The kit learned that the hard way
(its P6-3/4/5/6 cases): a shape fault that crashes the checker mid-verdict
loses every later check, and a crash is worse than a FAIL for a tool whose
contract is the same verdict on both sides of a match.
"""

from __future__ import annotations

__all__ = ["Report", "numeric_map"]


class Report:
    """A growing list of failure lines, and the one way to add to it."""

    def __init__(self) -> None:
        self.failures: list[str] = []

    def check(self, ok: object, message: str) -> bool:
        """Record *message* unless *ok* is truthy; return the verdict.

        The return value lets a caller skip a dependent check whose inputs the
        failed one has just shown to be unusable, rather than piling a
        derived complaint on top of a root cause.
        """
        if not ok:
            self.failures.append(message)
        return bool(ok)


def numeric_map(value: object) -> bool:
    """True for a NON-EMPTY per-group map of real numbers, and nothing else.

    `bool` is excluded explicitly -- it passes `isinstance(x, int)` -- and
    `None` has no meaning in a score or token table: the null-as-unclaimed
    convention belongs to `games_played_including_this` alone (kit SPEC §6.2).
    An empty map is refused too, because `total_score: {}` is present and
    dict-typed and still says nothing, which is how a result once slipped
    every league gate at once.
    """
    return (
        isinstance(value, dict)
        and bool(value)
        and all(
            isinstance(x, (int, float)) and not isinstance(x, bool) for x in value.values()
        )
    )
