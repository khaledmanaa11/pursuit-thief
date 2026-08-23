"""WHICH mover the kit bridge builds -- the `strategy.json` selector half.

Split from `test_brain_bridge.py` at the Segal Table 5 150-code-line ceiling. That
file is about what the bridge DOES with a brain once it holds one; these two cases
are about which brain it is handed in the first place, which is a config question.

The two protocols do not share a mover. `reference-v3` is sequential and
`pursuit-v1` is simultaneous, so `config/<role>/strategy.json` carries two
selectors -- `police_class`/`thief_class` for the v1.00 path and `kit_class` for
this one -- and the kit bridge must read its own. A kit process that silently fell
back to the simultaneous-turn mover would play a policy nothing measured, and no
gate on either side of the wire would report it.
"""

from __future__ import annotations

import random
from dataclasses import replace

import pytest

from pursuit.kit import brain_bridge as module
from pursuit.kit.brain_bridge import BrainBridge
from tests.unit.kit.bridge_fakes import (
    BOARD_SIZE,
    FakeAdapter,
    decision,
    fake_cfg,
    fake_language,
)

OWN = (3, 3)


def test_the_bridge_builds_the_kits_mover_not_the_v100_one(monkeypatch) -> None:
    """The kit path plays `kit_class`; the v1.00 selector is left untouched
    (docs/PRD_kit_thief.md §7)."""
    seen = {}

    def capture(cfg, **kw):
        seen.update(kw)
        return FakeAdapter(decision(OWN)), object(), fake_language()

    monkeypatch.setattr(module, "build_turn_collaborators", capture)
    cfg = fake_cfg(kit_class="kit_chaser")
    BrainBridge(cfg, "police", BOARD_SIZE, random.Random(17))
    assert seen["strategy"].brain_class == "kit_chaser"
    assert cfg.strategy.brain_class == "value_search"  # the v1.00 selector, untouched


def test_a_config_with_no_kit_class_is_refused_loudly(monkeypatch) -> None:
    """A kit process must never silently fall back to the simultaneous-turn
    mover: that is the regression this split exists to prevent."""
    monkeypatch.setattr(
        module, "build_turn_collaborators",
        lambda cfg, **kw: (FakeAdapter(decision(OWN)), object(), fake_language()),
    )
    cfg = fake_cfg()
    cfg.strategy = replace(cfg.strategy, kit_class="")
    with pytest.raises(AttributeError, match="kit_class"):
        BrainBridge(cfg, "police", BOARD_SIZE, random.Random(17))
