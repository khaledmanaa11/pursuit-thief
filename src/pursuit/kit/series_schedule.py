"""Which sub-games THIS role process plays, and the barrier it waits behind.

Our two seats are two processes (standing rule 2) and a league series alternates roles every
sub-game, so each process plays HALF the series: the police process takes the sub-games where
our team is police, the thief process takes the rest. Both compute the same schedule from the
same two group ids -- `natural_role` sorts them (the `game_id` sort) and `role_for` alternates
-- so neither seat has to be told which games are its own, and neither can disagree with the
opponent about it.

THE BARRIER BETWEEN OUR OWN TWO SEATS IS A FILE, NOT A MESSAGE. A shared queue or a shared
state object is exactly the leak rule 2 forbids. What the two processes do share is the
artifact directory, and one seat's finished `subgame_NN.json` appears exactly when that
sub-game settled -- so the other seat waits for that file and nothing else. Without the wait,
the second seat greets an opponent that is still mid-game with the first, and its greeting is
swallowed into a queue nobody will drain (kit WARNINGS section 5).

SELF-PLAY PINS THE SEATS, AND SAYS SO. `scripts/kit_launch.py --self-play` points our own two
processes at each other as if they were two teams; each has one brain and one role, so an
alternating schedule would ask the police process to play thief. Under `fixed_seat` every
sub-game is ours, in our own seat, and the per-sub-game handshake is the only barrier needed.
It is a rehearsal shape, never a league one.
"""

from __future__ import annotations

from pathlib import Path

from pursuit.kit.outcome import Role, natural_role, role_for
from pursuit.kit.report_summary import summary_name

__all__ = ["await_previous", "our_sub_games", "previous_summary", "series_dir"]

NO_OPPONENT = (
    "the role schedule needs the opponent's group id: it is the alphabetical sort of the two "
    "ids that decides who is police in the odd sub-games, and guessing it would put us in the "
    "wrong seat for the whole series"
)
WAITED_OUT = (
    "  our other seat has not written {name} within {budget:g}s -- opening the handshake "
    "anyway rather than abandoning a series we owe the opponent"
)


def our_sub_games(*, our_group: str, opponent_group: str | None, role_process: Role | str,
                  num_games: int, fixed_seat: bool = False) -> tuple[int, ...]:
    """The sub-game numbers THIS process plays, in order.

    Raises
    ------
    TypeError
        If `num_games` is not an int.
    ValueError
        If `num_games` is below one, if `role_process` is not a seat, or if the opponent's
        group id is unknown while the schedule alternates.
    """
    seat = Role(role_process)
    if isinstance(num_games, bool) or not isinstance(num_games, int):
        raise TypeError(f"num_games must be an int, got {type(num_games).__name__!r}")
    if num_games < 1:
        raise ValueError(f"a series is at least one sub-game, got {num_games}")
    numbers = tuple(range(1, num_games + 1))
    if fixed_seat:
        return numbers
    if not opponent_group:
        raise ValueError(NO_OPPONENT)
    natural = natural_role(our_group, opponent_group)
    return tuple(n for n in numbers if role_for(natural, n) is seat)


def series_dir(artifact_root: Path | str, game_id: str) -> Path:
    """`<artifact_root>/<game_id>` -- one flat directory per match, as the checker reads it.

    Raises ValueError for an empty `game_id`: the directory name IS the match identity, and a
    series written under a blank one cannot be joined to the opponent's bundle.
    """
    if not game_id:
        raise ValueError("a series directory is named by its game_id, which is not yet known")
    return Path(artifact_root) / game_id


def previous_summary(artifact_root: Path | str, game_id: str | None, n: int) -> Path | None:
    """The file our OTHER seat writes when sub-game `n - 1` settles, or None.

    None means there is nothing to wait for: the first sub-game has no predecessor, and
    without a `game_id` we cannot name the directory yet -- in which case the handshake's own
    budget is the only barrier, which is what the kit's single-process peer relies on anyway.
    """
    if isinstance(n, bool) or not isinstance(n, int):
        raise TypeError(f"sub-game number must be an int, got {type(n).__name__!r}")
    if n <= 1 or not game_id:
        return None
    return series_dir(artifact_root, game_id) / summary_name(n - 1)


async def await_previous(path: Path | None, *, budget: float, interval: float, clock,
                         log=print) -> bool:
    """Wait until *path* exists, or until OUR OWN budget runs out. True when it appeared.

    Running out is NOT a reason to stop: the file's absence is not proof that the other seat
    died, and abandoning the rest of a series leaves the opponent playing a match we quietly
    quit (kit `series.py`: every sub-game is played out even after one fails). The caller
    opens the handshake regardless and lets the negotiation budget classify what happens next.
    """
    if path is None:
        return True
    deadline = clock.now() + float(budget)
    while clock.now() < deadline:
        if path.is_file():
            return True
        await clock.rest(interval)
    log(WAITED_OUT.format(name=path.name, budget=budget))
    return False
