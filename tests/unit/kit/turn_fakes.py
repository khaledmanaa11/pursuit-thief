"""Stand-ins for everything a `SubGamePeer` talks to (house pattern: `bridge_fakes.py`).

Not a `test_*.py` module, so pytest never collects it and both turn test files share one set.
NO real brain, no provider, no config tree, no socket: the peer is handed a scripted mover and
a scripted talker, so every assertion is about the TURN LOOP rather than about strategy.

`plan_deception` is monkeypatched by `patch_plan`, exactly as `test_hint_bridge.py` does --
`turn_transport.plan_intent` rewinds the bridge's rng around a real call, and a canned plan is
what makes the flag it reads assertable.

The numbers below are the signed league terms (`config/<role>/kit.json`, cited to
`docs/PARAMETERS.md`) and the kit's own budget defaults (fact sheet E §3.4), transcribed here
so a test never loads a config tree.
"""

from __future__ import annotations

import random
from collections import deque
from types import SimpleNamespace

from pursuit.kit import turn_transport
from pursuit.kit.bridge_physics import engine_role
from pursuit.kit.budgets import Budgets
from pursuit.kit.deadlines import FakeClock
from pursuit.kit.kit_config_fields import KitTerms
from pursuit.kit.outcome import Role
from pursuit.kit.scent import REFERENCE_MODEL
from pursuit.kit.turn import SubGamePeer
from pursuit.shared.deception_types import ClaimKind, DeceptionPlan, Intent
from pursuit.shared.inference import NO_EVIDENCE, Region
from pursuit.shared.state import GameState

STAY = "STAY"
OTHER_SEAT = {"cop": "thief", "thief": "cop"}

TERMS = KitTerms(
    board_size=7, smell_grid_size=5, decay_per_step=0.1, emit_intensity=0.9,
    min_center_intensity=0.5, max_steps=35, survival_threshold=35, barriers_max=14,
    setting="New York", hint_max_words=15, axis_origin_corner="top-left", axis_start_index=0,
    thief_start=(3, 3), cop_start=(0, 0), num_games=6)
BUDGETS = Budgets(turn_timeout=180.0, poll_interval=0.5, inbound_buffer_limit=4,
                  audit_timeout=180.0, negotiation_timeout=180.0)
CFG = SimpleNamespace(terms=TERMS, scent_model=REFERENCE_MODEL)
GAME_PARAMS = SimpleNamespace(board_size=TERMS.board_size)


class MemoryTransport:
    """One end of an in-memory pair: a push lands in the OTHER end's queue."""

    def __init__(self) -> None:
        self.turns: deque = deque()
        self.audits: deque = deque()
        self.peer: MemoryTransport | None = None

    async def send_turn(self, message: dict) -> None:
        self._far().turns.append(dict(message))

    async def send_audit(self, payload: dict) -> None:
        self._far().audits.append(dict(payload))

    def poll_turn(self) -> dict | None:
        return self.turns.popleft() if self.turns else None

    def poll_audit(self) -> dict | None:
        return self.audits.popleft() if self.audits else None

    def _far(self) -> MemoryTransport:
        """The far end. Raises RuntimeError when this transport was never paired."""
        if self.peer is None:
            raise RuntimeError("MemoryTransport was never paired: nothing to push to")
        return self.peer


def transport_pair() -> tuple[MemoryTransport, MemoryTransport]:
    """Two ends wired to each other."""
    one, two = MemoryTransport(), MemoryTransport()
    one.peer, two.peer = two, one
    return one, two


class FakeBrain:
    """A `BrainBridge`-shaped double: a scripted token list, no strategy anywhere.

    `moves` is indexed by step (1-based) and runs out into STAY; `barriers` maps a step to the
    cell to wall that turn. `last_state` is set the way the real bridge sets it, with the
    opponent's seat holding a placeholder that nothing reading it can score.
    """

    def __init__(self, role: Role | str, moves=(), barriers=None, belief=None) -> None:
        self.seat = engine_role(Role(role).value)
        self.moves = list(moves)
        self.barriers = dict(barriers or {})
        self.belief = belief
        self.scent_field = None
        self.weights = None
        self.last_state: GameState | None = None
        self.calls: list[dict] = []

    def decide(self, *, step, own_cell, barriers, barriers_placed, legal_tokens,
               barrier_targets, rival_smell, inference, rival_claim=None):
        self.calls.append({"step": step, "own_cell": own_cell, "legal": legal_tokens,
                           "targets": barrier_targets, "smell": rival_smell,
                           "inference": inference, "claim": rival_claim})
        self.last_state = GameState(
            **{self.seat: tuple(own_cell), OTHER_SEAT[self.seat]: tuple(own_cell)},
            barriers=frozenset(barriers), barriers_placed=barriers_placed, turn=step)
        token = self.moves[step - 1] if step <= len(self.moves) else STAY
        return token, self.barriers.get(step)


class FakeHints:
    """A `HintBridge`-shaped double: two async calls, a token report, and the rng seam."""

    def __init__(self, text: str = "quiet by the docks", inference=NO_EVIDENCE,
                 seed: int = 7) -> None:
        self.rng = random.Random(seed)
        self.language = SimpleNamespace(deception_config=SimpleNamespace())
        self.text = text
        self.inference = inference
        self.composed: list[dict] = []
        self.decoded: list[tuple] = []

    async def compose(self, **kwargs) -> str:
        self.composed.append(kwargs)
        return self.text

    async def decode(self, text: str, step: int):
        self.decoded.append((text, step))
        return self.inference

    def token_usage(self) -> dict:
        return {"calls": len(self.composed), "input_tokens": 0, "output_tokens": 0,
                "level": None, "available": False}


def patch_plan(monkeypatch, intent: Intent = Intent.TRUTH) -> DeceptionPlan:
    """Pin the plan `turn_transport.plan_intent` rebuilds, and return it."""
    plan = DeceptionPlan(intent=intent, kind=ClaimKind.LOCATION,
                         claimed_region=Region.NORTH, true_region=Region.NORTH)
    monkeypatch.setattr(turn_transport, "plan_deception", lambda *a, **k: plan)
    return plan


def build_peer(role: Role, transport, clock, *, moves=(), barriers=None, n: int = 1,
               text: str = "quiet by the docks", games: int = 0) -> SubGamePeer:
    """A peer for one seat, wired to fakes. `games` is the rule-38 declaration."""
    return SubGamePeer(
        cfg=CFG, game_params=GAME_PARAMS, role=role, sub_game_number=n,
        brain=FakeBrain(role, moves, barriers), hints=FakeHints(text), transport=transport,
        clock=clock, budgets=BUDGETS, group_name="khm-mn17", llm_model="template-fallback",
        code_version="1.00", num_games_declared=games, github_commit="c0ffee")


def peer_pair(monkeypatch, *, intent: Intent = Intent.TRUTH, moves=(), barriers=None,
              text: str = "quiet by the docks") -> tuple[SubGamePeer, SubGamePeer]:
    """A thief and a police peer wired to each other on ONE fake clock, plan pinned.

    The scripted `moves`/`barriers` belong to the POLICE seat: the thief's default STAY keeps
    it where the signed terms start it, which is what makes a scripted chase reach it.
    """
    patch_plan(monkeypatch, intent)
    clock = FakeClock()
    one, two = transport_pair()
    return (build_peer(Role.THIEF, one, clock),
            build_peer(Role.POLICE, two, clock, moves=moves, barriers=barriers, text=text))
