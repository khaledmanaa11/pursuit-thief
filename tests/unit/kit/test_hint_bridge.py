"""The async half of a kit half-turn: one hint decoded, the next composed.

`decode_incoming`, `compose_outgoing` and `plan_deception` are all
monkeypatched: no provider is reached, nothing is awaited that could hang,
and the assertions are about WHAT THIS MODULE HANDS THEM -- the turn budget,
the claim state, the refreshed degrade level -- which is the whole of its job.
"""

from __future__ import annotations

import random
from types import SimpleNamespace

import pytest

from pursuit.kit import hint_bridge as module
from pursuit.kit.hint_bridge import USAGE_KEYS, HintBridge
from pursuit.shared.deception_types import ClaimKind, DeceptionPlan, Intent
from pursuit.shared.inference import NO_EVIDENCE, Inference, Region
from pursuit.shared.state import GameState
from tests.unit.kit.bridge_fakes import FakeBudget, fake_language

CAP = 5
NET = SimpleNamespace(response_timeout=30.0, watchdog_threshold=60.0)
OWN = (3, 3)
STATE = GameState(cop=OWN, thief=(0, 0), barriers=frozenset(), barriers_placed=0, turn=4)
PLAN = DeceptionPlan(
    intent=Intent.TRUTH, kind=ClaimKind.LOCATION,
    claimed_region=Region.NORTH, true_region=Region.NORTH,
)


@pytest.fixture
def bridge(request):
    budget = getattr(request, "param", FakeBudget())
    return HintBridge(fake_language(budget=budget), NET, random.Random(17), CAP)


def _patch_compose(monkeypatch, text: str) -> list:
    seen: list = []

    async def compose(plan, context, *, timeout):
        seen.append({"plan": plan, "context": context, "timeout": timeout})
        return text

    monkeypatch.setattr(module, "compose_outgoing", compose)
    monkeypatch.setattr(module, "plan_deception", lambda *a, **k: seen.append(a) or PLAN)
    return seen


@pytest.mark.parametrize("cap", [0, -1, "15", 15.0, True, None])
def test_a_cap_that_is_not_a_positive_int_is_refused(cap: object) -> None:
    with pytest.raises(ValueError, match="hint_max_words"):
        HintBridge(fake_language(), NET, random.Random(0), cap)


async def test_an_empty_hint_decodes_to_no_evidence_without_a_call(
    bridge, monkeypatch
) -> None:
    """A silent opponent is not a provider call, and must never become one."""

    async def explode(*args, **kwargs):
        raise AssertionError("decode_incoming must not be reached for empty text")

    monkeypatch.setattr(module, "decode_incoming", explode)
    assert await bridge.decode("", 3) is NO_EVIDENCE
    assert await bridge.decode("   ", 3) is NO_EVIDENCE


async def test_a_hint_is_decoded_against_this_turns_budget(bridge, monkeypatch) -> None:
    seen: list = []
    reading = Inference(region=Region.NORTH, confidence=0.4, raw_text="up north")

    async def decode(text, context, *, timeout):
        seen.append((text, context, timeout))
        return reading

    monkeypatch.setattr(module, "decode_incoming", decode)
    assert await bridge.decode("I am up north", 3) is reading
    assert seen[0][0] == "I am up north"
    assert seen[0][1] is bridge.language.decode_context
    assert seen[0][2] == min(NET.response_timeout, NET.watchdog_threshold)


async def test_compose_claims_against_the_state_with_our_seat_already_moved(
    bridge, monkeypatch
) -> None:
    """A lie that contradicts our own action is not deception, it is noise."""
    seen = _patch_compose(monkeypatch, "Quiet by the docks")
    out = await bridge.compose(
        role="police", own_cell=OWN, destination=(2, 3), state=STATE,
        params=object(), belief=object(),
    )
    assert out == "Quiet by the docks"
    seat, claim_state, *_ = seen[0]
    assert seat == "cop"
    assert claim_state.cop == (2, 3)
    assert claim_state.thief == STATE.thief


async def test_compose_refuses_an_own_cell_that_disagrees_with_the_state(
    bridge, monkeypatch
) -> None:
    """A caller holding a stale state would otherwise seal a claim about the
    wrong cell, and a desync is far easier to fix than to detect at an audit."""
    _patch_compose(monkeypatch, "Quiet by the docks")
    with pytest.raises(ValueError, match="own_cell"):
        await bridge.compose(
            role="police", own_cell=(0, 0), destination=(0, 1), state=STATE,
            params=object(), belief=object(),
        )


async def test_compose_caps_and_strips_the_composed_text(bridge, monkeypatch) -> None:
    _patch_compose(monkeypatch, "I am 3 blocks over by the eastern docks tonight")
    out = await bridge.compose(
        role="thief", own_cell=STATE.thief, destination=(0, 1), state=STATE,
        params=object(), belief=object(),
    )
    assert not any(char.isdigit() for char in out)
    assert len(out.split()) <= CAP


@pytest.mark.parametrize("bridge", [FakeBudget(level="reduced")], indirect=True)
async def test_compose_refreshes_the_stale_degrade_level(bridge, monkeypatch) -> None:
    """04-10 carry-over K: `bluff_context.degrade_level` goes stale mid-game,
    so it is re-read from the gatekeeper before every call."""
    seen = _patch_compose(monkeypatch, "Quiet by the docks")
    await bridge.compose(
        role="cop", own_cell=OWN, destination=OWN, state=STATE,
        params=object(), belief=object(),
    )
    call = seen[-1]
    assert call["context"].degrade_level == "reduced"
    assert bridge.language.bluff_context.degrade_level == "stale"
    assert call["timeout"] == min(NET.response_timeout, NET.watchdog_threshold)


@pytest.mark.parametrize("bridge", [None], indirect=True)
async def test_compose_still_works_when_the_gatekeeper_carries_no_budget(
    bridge, monkeypatch
) -> None:
    seen = _patch_compose(monkeypatch, "Quiet by the docks")
    await bridge.compose(
        role="cop", own_cell=OWN, destination=OWN, state=STATE,
        params=object(), belief=object(),
    )
    assert seen[-1]["context"] is bridge.language.bluff_context


def test_token_usage_reports_the_gatekeepers_own_budget(bridge) -> None:
    usage = bridge.token_usage()
    assert tuple(usage) == USAGE_KEYS
    assert usage["calls"] == 3 and usage["input_tokens"] == 120
    assert usage["level"] == "full" and usage["available"] is True
    assert "extra" not in usage


@pytest.mark.parametrize("bridge", [None], indirect=True)
def test_token_usage_is_an_honest_not_measured_without_a_budget(bridge) -> None:
    """D-68's mail instance shape: zeros and `available: False`, never a
    fabricated total."""
    usage = bridge.token_usage()
    assert usage == {
        "calls": 0, "input_tokens": 0, "output_tokens": 0,
        "level": None, "available": False,
    }
    bridge.token_usage()["calls"] = 99
    assert bridge.token_usage()["calls"] == 0
