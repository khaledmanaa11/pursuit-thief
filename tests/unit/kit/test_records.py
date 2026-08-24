"""Sealing: the record chain the opponent re-hashes.

The load-bearing expectation is the nine-key move record transcribed from fact sheet C, which
is a REAL record out of the kit's own example bundle. If :func:`turn_payload` cannot reproduce
it key for key and spelling for spelling, our commits are computed over a different object than
the opponent's and every audit fails in good faith.
"""

from __future__ import annotations

import pytest

from pursuit.kit.canonical import commit
from pursuit.kit.records import (
    COMMIT,
    MOVED,
    NONCE,
    PAYLOAD,
    SETTLED,
    STEP_ZERO_TYPE,
    Sealer,
    hardware_spec,
    step_zero_payload,
    turn_payload,
)

#: Fact sheet C, "ordinary move record (the base nine keys), verbatim".
KIT_MOVE_RECORD = {
    "step": 1, "sub_game": 1, "role": "police", "state": "grid=7x7;self=[1, 0];barriers=[]",
    "position": [1, 0], "move": "MOVE:S", "intent": "truth",
    "hint": "Working south through the avenues, closing the block.", "verdict": "moved",
}

#: The kit's own `seal_step_zero` placeholder spec -- the six keys, its own fallback values.
KIT_SPEC = {"os": "any", "cpu_type": "unspecified", "cpu_cores": 0, "ram_gb": 0,
            "gpu_type": "none", "vram_gb": 0}

FIXED_NONCE = "0f1e2d3c4b5a69788796a5b4c3d2e1f0"


def test_turn_payload_reproduces_the_kits_own_nine_key_move_record() -> None:
    assert turn_payload(
        step=1, role="police", sub_game=1, state="grid=7x7;self=[1, 0];barriers=[]",
        position=(1, 0), move="MOVE:S", intent="truth",
        hint="Working south through the avenues, closing the block.",
        verdict=MOVED) == KIT_MOVE_RECORD


def test_turn_payload_refuses_a_token_verdict_or_role_the_audit_would_flag() -> None:
    base = {"step": 1, "sub_game": 1, "state": "s", "position": (0, 0), "intent": "truth",
            "hint": "h"}
    with pytest.raises(ValueError, match="not a wire token"):
        turn_payload(role="police", move="NE", verdict=MOVED, **base)
    with pytest.raises(ValueError, match="verdict"):
        turn_payload(role="police", move="STAY", verdict="captured", **base)
    with pytest.raises(ValueError, match="referee"):
        turn_payload(role="referee", move="STAY", verdict=SETTLED, **base)


def test_seal_returns_the_three_key_envelope_and_appends_it() -> None:
    sealer = Sealer(new_nonce=lambda: FIXED_NONCE)
    record = sealer.seal(KIT_MOVE_RECORD)
    assert set(record) == {PAYLOAD, NONCE, COMMIT}
    assert record[NONCE] == FIXED_NONCE
    assert record[COMMIT] == commit(KIT_MOVE_RECORD, FIXED_NONCE)
    assert sealer.records == [record]


def test_seal_refuses_a_payload_that_is_not_an_object() -> None:
    with pytest.raises(TypeError, match="payload must be a dict"):
        Sealer(new_nonce=lambda: FIXED_NONCE).seal([1, 2])  # type: ignore[arg-type]


def test_final_commit_is_empty_before_anything_is_sealed_then_tracks_the_last_record() -> None:
    sealer = Sealer(new_nonce=lambda: FIXED_NONCE)
    assert sealer.final_commit == ""
    sealer.seal({"step": 1})
    last = sealer.seal({"step": 2})
    assert sealer.final_commit == last[COMMIT]


def test_the_default_nonce_source_is_unpredictable_and_fresh_per_record() -> None:
    """Fact sheet A §4.3: the kit's seeded stream is deliberately NOT production."""
    sealer = Sealer()
    nonces = {sealer.seal({"step": step})[NONCE] for step in range(5)}
    assert len(nonces) == 5
    assert all(len(nonce) == 32 and int(nonce, 16) >= 0 for nonce in nonces)


def test_step_zero_payload_seals_the_nine_key_declaration_with_the_commit() -> None:
    """Rule 53: the commit the game ran on is sealed IN the step-0 declaration, not beside it."""
    payload = step_zero_payload(sub_game_number=1, group_name="khm-mn17", model="template",
                                code_version="1.00", num_games_declared=6,
                                github_commit="79ce3eec", spec=dict(KIT_SPEC))
    assert payload == {"step": 0, "type": STEP_ZERO_TYPE, "sub_game_number": 1,
                       "group_name": "khm-mn17", "model": "template", "code_version": "1.00",
                       "num_games_declared": 6, "github_commit": "79ce3eec", "spec": KIT_SPEC}


def test_step_zero_payload_narrows_a_wider_spec_to_the_six_kit_keys() -> None:
    spec = {**KIT_SPEC, "cpu_freq_mhz": 3693, "gpu_cores_or_cuda": "cuda"}
    payload = step_zero_payload(sub_game_number=2, group_name="g", model="m", code_version="1",
                                num_games_declared=0, github_commit="c0ffee", spec=spec)
    assert payload["spec"] == KIT_SPEC


def test_step_zero_payload_never_defaults_the_games_declared_count() -> None:
    """Rule 38: an unconfigured count must stop the run, not be sealed as a zero."""
    fields = {"sub_game_number": 1, "group_name": "g", "model": "m", "code_version": "1",
              "github_commit": "c0ffee", "spec": dict(KIT_SPEC)}
    with pytest.raises(TypeError, match="rule 38"):
        step_zero_payload(num_games_declared=None, **fields)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="rule 38"):
        step_zero_payload(num_games_declared=True, **fields)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="negative"):
        step_zero_payload(num_games_declared=-1, **fields)


def test_step_zero_payload_refuses_a_spec_with_a_hole_in_it() -> None:
    spec = {key: value for key, value in KIT_SPEC.items() if key != "vram_gb"}
    with pytest.raises(KeyError, match="vram_gb"):
        step_zero_payload(sub_game_number=1, group_name="g", model="m", code_version="1",
                          num_games_declared=0, github_commit="c0ffee", spec=spec)


def test_hardware_spec_is_re_exported_and_fills_the_declaration(monkeypatch) -> None:
    """The GPU probe is stubbed: a unit test must not shell out to `nvidia-smi`."""
    monkeypatch.setattr("pursuit.kit.records_spec._collect_gpu", dict)
    spec = hardware_spec()
    assert set(spec) == set(KIT_SPEC)
    payload = step_zero_payload(sub_game_number=1, group_name="g", model="m", code_version="1",
                                num_games_declared=6, github_commit="c0ffee", spec=spec)
    assert payload["spec"] == spec
