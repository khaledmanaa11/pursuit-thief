"""Standing up ONE seat for ONE sub-game, and the two facts it declares to open one.

Split from `series.py` at the Segal Table 5 150-code-line ceiling. Each function here is a
piece of per-sub-game construction that the runner would otherwise inline, and each is a
place a rehearsal has already differed from a league run:

* **Everything is fresh per sub-game.** New brain, new hint bridge, new engine, new trail, new
  inbox, new sealed chain, new nonce stream (rule 52). The factories are injected rather than
  called on a stored object precisely so nothing can be carried over by accident.
* **The four lock hashes are declared explicitly**, never defaulted. A silent default declares
  a model we are not running, and the locked-model comparison refuses only when both peers
  declared and DIFFER -- so a wrong declaration is worse than none.
* **The budgets are read, not re-derived.** `kit.json`'s block is the cited one (fact sheet E
  section 3.4); `Budgets.from_mapping` accepts the file's own `audit_wait`/`negotiation_wait`
  spellings and reconciles the set, so a lethal combination refuses at construction instead of
  self-terminating a healthy waiting peer mid-series.

A REFUSED HANDSHAKE IS STILL A SUB-GAME, AND IT IS NOT A SETTLED ONE. The row exists because
leaving it out would shorten the series, and a report that quietly drops a game is what rule 35
punishes on BOTH teams -- so it is written, zeroed, naming the exact refusal code. It is
reported UNSETTLED (`series.play_one`) because there was no agreed game to settle: a timeout
happens inside a constitution both sides signed, a refusal means we never reached one.
"""

from __future__ import annotations

from dataclasses import asdict

from pursuit.kit.budgets import Budgets
from pursuit.kit.client import PeerUnreachable
from pursuit.kit.config import KitConfig
from pursuit.kit.locks import our_locks
from pursuit.kit.negotiate import Refused, refusal_control
from pursuit.kit.outcome import Outcome
from pursuit.kit.series_artifacts import subgame_summary, token_columns
from pursuit.kit.series_wire import SeriesTransport
from pursuit.kit.turn import SubGamePeer

__all__ = ["SMELL_BINDING", "budgets_from", "build_peer", "our_lock_hashes",
           "push_refusal", "refused_summary", "reveal_ours"]

#: The registered `smell_binding` this peer declares. `none` is the unbound default -- the
#: whole of today's wire -- registered so that "unauthenticated grid" is a state we can SAY
#: rather than a silence an opponent cannot tell from ignorance. A structural token, not a
#: value, which is why it is named here and not in `kit.json`.
SMELL_BINDING = "none"

#: The audit shape a sub-game that never revealed anything carries.
NO_AUDIT = {"passed": False, "verified_steps": 0, "failed_steps": [], "skipped": True}

UNREACHABLE_REVEAL = (
    "  our reveal never reached the opponent ({detail}) -- recording an audit exchange that "
    "did NOT happen, which leaves a played sub-game unsettled by rule"
)


def budgets_from(cfg: KitConfig) -> Budgets:
    """The reconciled timing budgets of `kit.json`, read straight off the loaded config."""
    return Budgets.from_mapping(asdict(cfg.budgets))


def our_lock_hashes(cfg: KitConfig) -> dict:
    """The four `<family>_sha256` extras this peer declares at negotiate."""
    return our_locks(cfg.scent_model, cfg.wire_shape, cfg.info_mode, SMELL_BINDING)


def build_peer(runner, n: int) -> SubGamePeer:
    """One seat of sub-game *n*, with a brain and a hint bridge built fresh for it.

    Raises whatever the factories raise -- a seat we cannot build is a bug in this process,
    and playing on with a half-wired one would seal records nobody can explain.
    """
    brain = runner.brain_factory(runner.role_process, n)
    hints = runner.hint_factory(brain, n)
    return SubGamePeer(
        cfg=runner.cfg, game_params=runner.agent_cfg.params, role=runner.role_process,
        sub_game_number=n, brain=brain, hints=hints,
        transport=SeriesTransport(runner.client, runner.inboxes), clock=runner.clock,
        budgets=runner.budgets, group_name=runner.group_name, llm_model=runner.llm_model,
        code_version=runner.code_version, num_games_declared=runner.num_games_declared,
        github_commit=runner.code_commit,
    )


async def reveal_ours(peer: SubGamePeer, outcome: Outcome | str, *, log=print) -> bool:
    """Push our end-of-sub-game reveal; True when the opponent's tool accepted it.

    False is recorded, never hidden: an unsettled played sub-game with an honest reason beats
    a result artifact that claims an audit exchange which did not happen.
    """
    try:
        await peer.send_audit(Outcome(outcome).value)
    except PeerUnreachable as exc:
        log(UNREACHABLE_REVEAL.format(detail=type(exc).__name__))
        return False
    return True


async def push_refusal(runner, refused: Refused, n: int) -> bool:
    """Tell the opponent WHY we refused. True when the control message was accepted.

    Every tool in this wire answers `{"ok": True}`, so a refusal cannot be a return value; the
    kit's own peer therefore never tells the other side why it left, and two teams burn a
    league window discovering it. Failure to deliver is expected and tolerated -- a peer that
    is not there is exactly the case a refusal often describes.
    """
    message = refusal_control(refused, sender=runner.role_process.value, sub_game_number=n)
    try:
        await runner.client.send_control(message.to_wire())
    except PeerUnreachable:
        return False
    return True


def refused_summary(runner, n: int, note: str) -> dict:
    """The zeroed technical-loss row a refused handshake leaves. Never marked settled."""
    return subgame_summary(
        n=n, game_id=runner.game_id, game_uid=runner.game_uid, our_group=runner.our_group,
        opponent_group=runner.opponent_group or "", role=runner.role_process,
        outcome=Outcome.TECHNICAL_LOSS, steps=0, audit=dict(NO_AUDIT),
        opponent_audit_present=False, tokens=token_columns({}), records=[],
        opponent_records_count=0, note=note, github_commit=runner.code_commit,
    )
