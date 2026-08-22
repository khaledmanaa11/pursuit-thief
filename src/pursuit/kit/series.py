"""Our half of a whole league series: the sub-games this seat plays, start to settled.

One series is one opponent, `terms.num_games` sub-games, roles alternating, one `game_uid`.
This runner drives exactly ONE side of it -- ours -- and only the sub-games this role process
owns; the other half belongs to our other seat, which is a separate process holding no shared
state with this one (standing rule 2). What the two share is a directory, and
`series_schedule` explains why that is the only barrier between them.

The shape is the kit's `netplay.play_series` (fact sheet E sections 2-4), assembled from the
pieces that carry their own reasoning: `series_setup` (identity, schedule, budgets),
`series_schedule` (whose sub-game is this), `series_handshake` (the greeting exchange),
`series_subgame` (the step loop and the audit), `series_seat` (per-sub-game construction) and
`series_artifacts` (what settles onto disk).

TWO RULES SURVIVE FROM THE KIT AND ARE THE POINT OF THIS FILE:

* **Every sub-game is played out, even after one fails.** A series is `num_games` games;
  quitting early leaves the opponent playing a match we had abandoned, and a refused handshake
  therefore becomes a recorded technical-loss row rather than an early return.
* **A series that did not fully settle produces no result artifact.** That guard belongs to
  `kit/report.py`; what happens here is that `settled` is computed per row by the one
  settlement rule and reported honestly, so the reporter has something true to refuse on.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from pursuit.kit.negotiate import Agreed, Refused
from pursuit.kit.outcome import Outcome, settled_outcome
from pursuit.kit.series_artifacts import subgame_summary, token_columns, write_sub_game
from pursuit.kit.series_handshake import handshake
from pursuit.kit.series_schedule import await_previous, previous_summary
from pursuit.kit.series_seat import build_peer, push_refusal, refused_summary, reveal_ours
from pursuit.kit.series_setup import SeriesSeat
from pursuit.kit.series_subgame import await_reveal, play_sub_game
from pursuit.kit.series_wire import drain_queue

__all__ = ["SeriesReport", "SeriesRunner"]

OPENING = "\n  sub-game {n}: we are {role} against {opponent}"
SETTLED_LINE = "  settled: {outcome} after {steps} steps; opponent audit {verdict}"
VERIFIED = "Verified OK"
NOT_VERIFIED = "NOT verified"
NO_GREETING = (
    "nobody greeted us inside the negotiation budget and no opponent group is configured, so "
    "there is no schedule to play: PURSUIT_OPPONENT_GROUP names the team we expect"
)


@dataclass
class SeriesReport:
    """What our side of one series amounts to. `settled` is the reporter's gate."""

    game_id: str = ""
    game_uid: str = ""
    summaries: list[dict] = field(default_factory=list)
    settled: bool = True
    note: str = ""
    #: How many sub-games this seat's schedule gave it. A series that produced fewer
    #: summaries than that dropped one, which is the shape rule 35 punishes on both teams.
    expected: int = 0


class SeriesRunner(SeriesSeat):
    """Plays the sub-games THIS role process owns, against one live opponent."""

    async def run(self) -> SeriesReport:
        """Play every sub-game we own. One refusal never abandons the rest of the series."""
        report = SeriesReport()
        if not await self.resolve_opponent():
            report.settled, report.note = False, NO_GREETING
            return report
        numbers = self.schedule()
        report.expected = len(numbers)
        for number in numbers:
            self.log(OPENING.format(n=number, role=self.role_process.value,
                                    opponent=self.opponent_group))
            summary, settled = await self.play_one(number)
            report.summaries.append(summary)
            report.settled = report.settled and settled
            drain_queue(self.inboxes.turns)
        report.game_id, report.game_uid = self.game_id, self.game_uid
        return report

    async def play_one(self, n: int) -> tuple[dict, bool]:
        """One sub-game end to end: `(summary, settled?)`. A refusal is recorded, not raised.

        A REFUSED HANDSHAKE LEAVES A ROW AND IS NOT SETTLED. The row exists because a series
        that quietly drops a sub-game is what rule 35 punishes, and it is unsettled because
        there was no agreed game to settle: a timeout happens INSIDE a constitution both sides
        signed, a refusal means we never reached one, and the two must not read alike.
        """
        await await_previous(previous_summary(self.artifact_root, self.game_id, n),
                             budget=self.budgets.turn_timeout * self.cfg.terms.max_steps,
                             interval=self.budgets.poll_interval, clock=self.clock, log=self.log)
        try:
            self.adopt(await self._greet(n), n)
        except Refused as exc:
            self.log(f"  {exc}")
            await push_refusal(self, exc, n)
            return refused_summary(self, n, str(exc)), False
        return await self._play_settled(n)

    async def _greet(self, n: int) -> Agreed:
        """The per-sub-game handshake, on our own negotiation budget."""
        return await handshake(
            cfg=self.cfg, client=self.client, inboxes=self.inboxes, our_group=self.our_group,
            identity=self.identity, locks=self.locks, role=self.role_process, n=n,
            opponent_group=self.opponent_group, budget=self.budgets.negotiation_timeout,
            interval=self.budgets.poll_interval, clock=self.clock, log=self.log)

    async def _play_settled(self, n: int) -> tuple[dict, bool]:
        """Play, exchange reveals, settle, and write the three files the sub-game leaves.

        The audit exchange is TWO-SIDED and both halves are required: our verdict on their
        revealed chain, and their tool's acceptance of ours. One side alone settles nothing.
        """
        peer = build_peer(self, n)
        peer.seal_step_zero()
        outcome = await play_sub_game(peer, budgets=self.budgets, clock=self.clock, log=self.log)
        accepted = await reveal_ours(peer, outcome, log=self.log)
        reveal = await await_reveal(peer, budgets=self.budgets, clock=self.clock, log=self.log)
        present, passed = reveal.present and accepted, reveal.passed and accepted
        final, settled = settled_outcome(outcome, present, passed)
        self.log(SETTLED_LINE.format(outcome=final.value, steps=peer.step,
                                     verdict=VERIFIED if passed else NOT_VERIFIED))
        summary = self._summary(n, peer, outcome, reveal, accepted)
        write_sub_game(self.series_dir, summary, settled=final,
                       terms=self.cfg.terms.terms_dict(), opponent_records=reveal.records)
        return summary, settled

    def _summary(self, n: int, peer, outcome: Outcome, reveal, accepted: bool) -> dict:
        """The PLAYED outcome plus the audit evidence -- see `series_artifacts`' docstring."""
        return subgame_summary(
            n=n, game_id=self.game_id, game_uid=self.game_uid, our_group=self.our_group,
            opponent_group=self.opponent_group or "", role=self.role_process, outcome=outcome,
            steps=peer.step, audit=reveal.result.to_wire() if reveal.result else {},
            opponent_audit_present=accepted, tokens=token_columns(peer.tokens()),
            records=peer.records, opponent_records_count=len(reveal.records), note=peer.note,
            github_commit=self.code_commit)
