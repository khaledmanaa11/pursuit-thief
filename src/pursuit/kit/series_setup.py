"""Who we are playing, which sub-games are ours, and what this seat was handed.

Split from `series.py` at the Segal Table 5 150-code-line ceiling: everything a series needs
settled BEFORE the first greeting lives here, and `SeriesRunner` inherits it. The split is
mechanical, but it isolates the two decisions that are wrong-in-silence rather than
wrong-loudly:

**THE MATCH IDENTITY IS DERIVED, NEVER ACCEPTED.** `game_id` is the sorted join of the two
group ids and `game_uid` is a pure function of the signed terms and that same sorted pair, so
both sides reach them independently. A declared uid is only ever COMPARED against our own
derivation (`negotiate.verify_peer`). Two counted reports naming one match by two uids are
contradictory and score zero for both teams, and the cheapest way to get there is to trust the
value the other side sent.

**ONE SERIES, ONE OPPONENT.** Identical signed terms make a third team's greeting pass the
pairing and uid checks -- both are derived from terms and from ids that team supplies. Without
`_adopt`'s pin, its sub-games would be aggregated into the first opponent's artifact set.

Nothing here is defaulted from a game rule. `num_games_declared` is rule-38 territory and is
required; `num_games` overrides the signed series length only for the self-play rehearsal,
which is also the only shape where `fixed_seat` pins both processes to their own role.
"""

from __future__ import annotations

from pathlib import Path

from pursuit.kit.canonical import game_id as derive_game_id
from pursuit.kit.canonical import game_uid as derive_game_uid
from pursuit.kit.negotiate import Agreed, Refused
from pursuit.kit.outcome import Role
from pursuit.kit.series_artifacts import head_commit
from pursuit.kit.series_handshake import learn_opponent
from pursuit.kit.series_schedule import our_sub_games, series_dir
from pursuit.kit.series_seat import budgets_from, our_lock_hashes
from pursuit.shared.version import VERSION

__all__ = ["MIXED_OPPONENTS", "SeriesSeat"]

#: `SPAR-N08` is the id-level refusal, and a bystander answering our series is an id-level
#: fault: the greeting is well-formed and correctly signed, it simply belongs to somebody else.
BYSTANDER_CODE = "SPAR-N08"
MIXED_OPPONENTS = (
    "sub-game {n}: a DIFFERENT group ({named!r}) answered a series opened with {known!r} -- "
    "refusing to mix two opponents into one artifact set"
)


class SeriesSeat:
    """One seat's standing facts: identity, schedule, budgets, and its injected collaborators."""

    def __init__(self, *, cfg, agent_cfg, our_group: str, group_name: str,
                 opponent_group: str | None, role_process: Role | str, inboxes, client,
                 brain_factory, hint_factory, clock, artifact_root: Path | str, identity: dict,
                 llm_model: str, num_games_declared: int, num_games: int | None = None,
                 fixed_seat: bool = False, code_version: str = VERSION,
                 code_commit: str | None = None, log=print) -> None:
        """Wire one seat. `code_commit` defaults to this working tree's HEAD (rule 53)."""
        self.cfg, self.agent_cfg = cfg, agent_cfg
        self.our_group, self.group_name = our_group, group_name
        self.opponent_group = opponent_group
        self.role_process = Role(role_process)
        self.inboxes, self.client = inboxes, client
        self.brain_factory, self.hint_factory = brain_factory, hint_factory
        self.clock = clock
        self.artifact_root = Path(artifact_root)
        self.identity, self.llm_model = identity, llm_model
        self.num_games_declared = num_games_declared
        self.num_games = cfg.terms.num_games if num_games is None else num_games
        self.fixed_seat = fixed_seat
        self.code_version = code_version
        self.code_commit = head_commit() if code_commit is None else code_commit
        self.log = log
        self.budgets = budgets_from(cfg)
        self.locks = our_lock_hashes(cfg)
        self.game_id, self.game_uid = "", ""
        self._identify()

    def _identify(self) -> None:
        """Derive `game_id`/`game_uid` as soon as the opponent is known."""
        if not self.opponent_group:
            return
        terms = self.cfg.terms.terms_dict()
        self.game_id = derive_game_id(self.our_group, self.opponent_group)
        self.game_uid = derive_game_uid(terms, self.our_group, self.opponent_group)

    @property
    def series_dir(self) -> Path:
        """The one flat directory this series' artifacts are written into."""
        return series_dir(self.artifact_root, self.game_id)

    def schedule(self) -> tuple[int, ...]:
        """The sub-game numbers this process plays, in order."""
        return our_sub_games(
            our_group=self.our_group, opponent_group=self.opponent_group,
            role_process=self.role_process, num_games=self.num_games,
            fixed_seat=self.fixed_seat)

    async def resolve_opponent(self) -> bool:
        """Learn who is on the other end when nobody told us. False when nobody greeted.

        The greeting we read is put back, not consumed: the handshake still has to verify it.
        """
        if self.opponent_group:
            return True
        named = await learn_opponent(self.inboxes, budget=self.budgets.negotiation_timeout,
                                     interval=self.budgets.poll_interval, clock=self.clock)
        if not named:
            return False
        self.opponent_group = named
        self._identify()
        return True

    def adopt(self, agreed: Agreed, n: int) -> None:
        """Pin the match identity from an accepted greeting, or refuse a second opponent."""
        if self.opponent_group and agreed.opponent_group != self.opponent_group:
            raise Refused(BYSTANDER_CODE, MIXED_OPPONENTS.format(
                n=n, named=agreed.opponent_group, known=self.opponent_group))
        self.opponent_group = agreed.opponent_group
        self.game_id, self.game_uid = agreed.game_id, agreed.game_uid
