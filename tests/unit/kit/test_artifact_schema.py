"""The declaration's per-group seal, and the `_schema` prose we chose not to copy.

`sign_group_block` is checked against the pinned example bundle: stripped of the
two derived keys, each of the fixture's two group blocks must re-seal to the
digests the fixture ships (`hardware_spec_sha256`, `signature`). Reproducing
someone else's shipped digest from our own serializer is the whole point --
it is the same check the opponent runs on the block we publish.

The two hardware blocks in the bundle carry DIFFERENT key sets on purpose
(`gpu_model`/`python` against `gpu_type`/`gpu_cores_or_cuda`): there is no fixed
hardware schema, so whatever is declared is what gets hashed.

The prose tests pin a decision rather than a format. The kit's own `_schema`
strings carry two claims about the RUN ("the nonces are DERIVABLE BY DESIGN",
"the league fields below are ARMED because this is a counted series"); frozen
into a constant and emitted from an uncounted warm-up, the second is a false
declaration under App. E rules 37-38. Ours describe the format and assert
nothing about the game -- the posture lives in the caller-supplied `league`
block, where it can be told the truth.
"""

from __future__ import annotations

import pytest

from pursuit.kit.artifact_schema import (
    CONFIG_SCHEMA,
    DECLARATION_SCHEMA,
    LOG_SCHEMA,
    RESULT_SCHEMA,
    SIGNATURE_PREFIX,
    sign_group_block,
)
from pursuit.kit.canonical import canonical_hash
from tests.unit.kit.test_artifacts import bundle_doc

DERIVED = ("hardware_spec_sha256", "signature")
GROUPS = bundle_doc("declaration")["groups"]


def _unsealed(key: str) -> dict:
    return {k: v for k, v in GROUPS[key].items() if k not in DERIVED}


@pytest.mark.parametrize("key", ["group_1", "group_2"])
def test_seal_reproduces_the_fixture_digests(key: str) -> None:
    sealed = sign_group_block(_unsealed(key))
    assert sealed["hardware_spec_sha256"] == GROUPS[key]["hardware_spec_sha256"]
    assert sealed["signature"] == GROUPS[key]["signature"]
    assert sealed == GROUPS[key]


def test_the_signature_is_prefixed_and_inserted_last() -> None:
    sealed = sign_group_block(_unsealed("group_1"))
    assert list(sealed)[-1] == "signature"
    assert sealed["signature"].startswith(SIGNATURE_PREFIX)
    digest = sealed["signature"].removeprefix(SIGNATURE_PREFIX)
    assert len(digest) == 64 and int(digest, 16) >= 0


def test_the_signature_excludes_itself_from_its_own_preimage() -> None:
    block = _unsealed("group_1")
    sealed = sign_group_block(block)
    preimage = {k: v for k, v in sealed.items() if k != "signature"}
    assert sealed["signature"] == SIGNATURE_PREFIX + canonical_hash(preimage)


def test_re_sealing_an_already_signed_block_drops_the_stale_digest() -> None:
    once = sign_group_block(_unsealed("group_2"))
    twice = sign_group_block(once)
    assert twice == once, "a stale digest must never be hashed into the new one"
    forged = {**once, "signature": "sha256:" + "0" * 64}
    assert sign_group_block(forged) == once


def test_sealing_copies_rather_than_mutating_the_caller_s_block() -> None:
    block = _unsealed("group_1")
    before = dict(block)
    sign_group_block(block)
    assert block == before


def test_a_moved_hardware_spec_moves_both_derived_keys() -> None:
    block = _unsealed("group_1")
    moved = sign_group_block({**block, "hardware_spec": {**block["hardware_spec"], "ram_gb": 64}})
    assert moved["hardware_spec_sha256"] != GROUPS["group_1"]["hardware_spec_sha256"]
    assert moved["signature"] != GROUPS["group_1"]["signature"]


def test_a_block_declaring_no_hardware_gets_no_hardware_digest() -> None:
    sealed = sign_group_block({"group_id": "khm-mn17"})
    assert set(sealed) == {"group_id", "signature"}


@pytest.mark.parametrize("bad", [None, ["group_id"], "group_1", 7])
def test_seal_refuses_anything_that_is_not_a_block(bad: object) -> None:
    with pytest.raises(TypeError, match="must be a dict"):
        sign_group_block(bad)


PROSE = (DECLARATION_SCHEMA, CONFIG_SCHEMA, LOG_SCHEMA, RESULT_SCHEMA)


@pytest.mark.parametrize("text", PROSE)
def test_the_prose_describes_the_format_and_claims_nothing_about_the_run(text: str) -> None:
    assert text and len(set(PROSE)) == len(PROSE)
    assert "DERIVABLE BY DESIGN" not in text, "our nonces are secrets.token_hex(16)"
    assert "ARMED because" not in text, "posture is a runtime fact, never a constant"
