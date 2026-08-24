"""One seat of one kit sub-game: seal, push, receive, adjudicate, reveal.

The port of the league kit's `sparring/turnloop.py` onto this project's own strategy and
language layers. Its `policy.decide(obs, rng)` becomes our `BrainBridge`, its
`TemplateHintProvider` becomes our `HintBridge`, and its seeded `random` nonces become
`secrets` (fact sheet A §4.3): a predictable nonce makes the commitment hide nothing.

**Fresh per sub-game, never carried over** -- new engine, new trail, new inbox, new sealed
chain, new nonce stream (rule 52). Nothing here is shared between our two role processes
(standing rule 2): the object holds one seat's local truth and never the rival's cell.

**The thief moves first.** That order is the reference implementation's and is NOT covered by
the `wire_shape` lock; a peer that plays police-first deadlocks after a perfect handshake. The
loop that sequences it belongs to the caller (SERIES); this object only ever plays its own
half-turn and reads the opponent's.

Three splits carry what does not fit under the 150-code-line ceiling and are re-exported here
so callers have ONE import path: `turn_transport` (the `Transport` protocol and the outbound
half), `turn_adjudicate` (the receiver contract and the settlement switch), and `turn_terminal`
(the last owed message and the audit exchange).
"""

from __future__ import annotations

from pursuit.kit import records as rec
from pursuit.kit import turn_adjudicate as adj
from pursuit.kit import turn_terminal as terminal
from pursuit.kit import turn_transport as wire
from pursuit.kit.audit import AuditResult
from pursuit.kit.deadlines import Budgets, Clock, DeadlineTracker
from pursuit.kit.inbox import Inbox
from pursuit.kit.messages import AuditPayload, TurnMessage
from pursuit.kit.outcome import Outcome, Role
from pursuit.kit.turn_transport import Transport
from pursuit.shared.inference import NO_EVIDENCE, Inference

__all__ = ["SubGamePeer", "Transport"]


class SubGamePeer:
    """One side of one sub-game. Fresh per sub-game -- never reused across them."""

    def __init__(self, *, cfg, game_params, role: Role | str, sub_game_number: int, brain,
                 hints, transport: Transport, clock: Clock, budgets: Budgets,
                 group_name: str, llm_model: str, code_version: str,
                 num_games_declared: int, github_commit: str) -> None:
        """Wire one seat. `game_params` is the signed `GameParams` the deception planner
        reads; the five declaration values are sealed once by :meth:`seal_step_zero`.
        `num_games_declared` is rule-38 territory and `github_commit` is rule-53's --
        neither is ever defaulted, here or anywhere."""
        self.cfg, self.terms, self.params = cfg, cfg.terms, game_params
        self.role, self.n = Role(role), sub_game_number
        self.brain, self.hints, self.transport = brain, hints, transport
        self.clock, self.budgets = clock, budgets
        self.declaration = {"group_name": group_name, "model": llm_model,
                            "code_version": code_version, "github_commit": github_commit,
                            "num_games_declared": num_games_declared}
        self.engine = wire.build_engine(cfg, self.role)
        self.sealer = rec.Sealer()
        self.inbox = Inbox(window=budgets.inbound_buffer_limit)
        self.deadline = DeadlineTracker(clock)
        self.step, self.outcome, self.note = 0, None, ""
        self.last_hint, self.last_inference = None, NO_EVIDENCE
        #: The answer we owe their last claim, waiting to ride the next message out, and the
        #: cell we last CLAIMED (police only) -- what lets a `caught: true` be classified.
        self.pending_answer = self.last_claim = None
        self.settled, self._cap_noted = adj.Settlement(), False

    def seal_step_zero(self) -> dict:
        """Seal the signed declaration the book asks for before the first move (rules 24/53).

        Sealed into our chain and never transmitted: there is no step-0 tool and no step-0
        message; it is disclosed inside `submit_audit`.
        """
        return self.sealer.seal(rec.step_zero_payload(
            sub_game_number=self.n, spec=rec.hardware_spec(), **self.declaration))

    def seal_action(self, move: str, intent: str, hint: str, verdict: str) -> dict:
        """Seal one nine-key half-turn payload for the CURRENT step and chain it."""
        return self.sealer.seal(rec.turn_payload(
            step=self.step, role=self.role, sub_game=self.n,
            state=self.engine.state_string(), position=list(self.engine.position),
            move=move, intent=intent, hint=hint, verdict=verdict))

    async def take_turn(self) -> TurnMessage:
        """One own half-turn: decide, act, speak, seal, and hand the caller the message.

        The cop claims its OWN current cell on every turn -- there is no "claim sometimes"
        here, and under hidden positions it is a gamble the thief must answer honestly. The
        answer we owe from THEIR last claim rides out now: computed and discarded, the cop
        could never learn it captured anyone.
        """
        self.step += 1
        self.engine.step = self.step
        token, barrier, stood = wire.choose_action(
            self.brain, self.engine, self.step, self.last_inference)
        hint, intent = await wire.compose_hint(
            self.hints, self.brain, role=self.role.value, own_cell=stood,
            destination=self.engine.position, params=self.params,
            board_size=self.terms.board_size)
        grid = self.engine.trail.full_turn(self.engine.position)
        verdict = rec.PLACED_BARRIER if barrier is not None else rec.MOVED
        record = self.seal_action(token, intent, hint, verdict)
        self.last_claim = list(self.engine.position) if self.role is Role.POLICE else None
        message = wire.turn_message(
            step=self.step, role=self.role, commit=record[rec.COMMIT], hint=hint,
            smell_grid=grid, timestamp=self.clock.stamp(), barrier=barrier,
            claim=self.last_claim, answer=self.pending_answer,
            survived=self.engine.survived())
        self.pending_answer = None
        return message

    async def terminal_message(self) -> TurnMessage | None:
        """The last sealed record we owe after the game ended for us -- see `turn_terminal`."""
        return terminal.final_message(self)

    def receive(self, raw: dict) -> list[TurnMessage]:
        """Hand one arrival to the receiver contract; get back what is ready to apply."""
        applied, self._cap_noted = adj.apply_inbound(
            self.inbox, self.engine, raw, hint_max_words=self.terms.hint_max_words,
            cap_noted=self._cap_noted)
        for msg in applied:
            self.last_hint = msg.hint
        return applied

    async def decode_last_hint(self) -> Inference:
        """Read the last inbound hint into an `Inference` the brain may see next turn."""
        self.last_inference = await self.hints.decode(self.last_hint or "", self.step)
        return self.last_inference

    def answer(self, msg: TurnMessage) -> dict | None:
        """Compute the honest answer to their capture claim AND queue it for the wire."""
        answer = self.engine.answer_capture_claim(msg.capture_claim)
        if answer is not None:
            self.pending_answer = answer
        return answer

    def adjudicate(self, msg: TurnMessage, answer: dict | None) -> Outcome | None:
        """Settle from what this seat is entitled to know, or None to play on."""
        verdict = adj.adjudicate(self.engine, self.role, msg, answer,
                                 last_claim=self.last_claim, step=self.step,
                                 max_steps=self.terms.max_steps)
        if verdict.outcome is not None:
            self.settled, self.outcome = verdict, verdict.outcome
        return verdict.outcome

    async def send_audit(self, result_claim: str) -> AuditPayload:
        """Reveal our records and nonces. Split from verification on purpose: both sides must
        have revealed before either can verify, or whoever goes first records a skipped audit
        against an inbox the other has not written to yet."""
        mine = AuditPayload(sender=self.role.value, records=self.records,
                            result_claim=result_claim)
        await self.transport.send_audit(mine.to_wire())
        return mine

    def verify_audit_if_ready(self) -> AuditResult | None:
        """Their reveal re-hashed with OUR serializer, or None while it has not arrived."""
        return terminal.verify_if_ready(self)

    def fail(self, note: str) -> Outcome:
        """Classify a rules-breaking arrival or an illegal state as a technical loss."""
        self.note = note
        self.outcome = Outcome.TECHNICAL_LOSS
        return self.outcome

    @property
    def records(self) -> list[dict]:
        """The sealed chain, step 0 first. Revealed only at `send_audit`."""
        return self.sealer.records

    def tokens(self) -> dict:
        """The language gatekeeper's own token report, for the sub-game summary."""
        return self.hints.token_usage()
