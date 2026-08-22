"""Writing the two match-level artifacts, and sending the one that gets mailed.

THE WRITER CHECKS ITS OWN OUTPUT. `write_series_artifacts` runs our port of the
opponent's checker over the directory it has just written and raises rather
than returning a bundle that fails it, so the first time a counted report is
checked is never by the person grading it.

NOTHING HERE SENDS. The transport is a fake, exactly as `test_live_send.py`
drives it: no credential, no network, no browser. What a fake can prove is that
the shipped chain is the one used and that the report arrives attached; the
delivered half stays a human's.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

from pursuit.kit.bundle_check import validate_bundle  # noqa: E402
from pursuit.kit.consensus import (  # noqa: E402
    CONSENSUS_KEY,
    result_signature,
    verify_signed_result,
)
from pursuit.kit.report import (  # noqa: E402
    BundleInvalidError,
    SendRefusedError,
    load_series,
    send_result,
    write_series_artifacts,
)
from tests.unit.kit.report_fixtures import (  # noqa: E402
    NUM_GAMES,
    OURS,
    PAIR,
    SCORES,
    SHIPPED_POLICE,
    TERMS,
    TIE_SCORE,
    alternating,
    fake_transport,
    group_blocks,
    series,
    write_series,
)

REHEARSAL_ADDRESS = "rehearsal@example.test"


def _write(directory: Path, *, artifacts: bool = True, confirmed: bool = False) -> list[Path]:
    write_series(directory, series(alternating()), artifacts=artifacts)
    return write_series_artifacts(
        directory, load_series(directory, NUM_GAMES),
        groups=PAIR, group_blocks=group_blocks(), scores=SCORES,
        tie_score=TIE_SCORE, terms=TERMS, confirmed=confirmed,
    )


def test_the_written_bundle_passes_the_opponents_checker(tmp_path):
    written = _write(tmp_path)
    assert [path.name for path in written] == [
        f"declaration_{PAIR[0]}-vs-{PAIR[1]}.json", f"result_{PAIR[0]}-vs-{PAIR[1]}.json"
    ]
    assert validate_bundle(tmp_path, terms=TERMS, tie_score=TIE_SCORE) == []


def test_the_result_carries_a_settlement_signature_it_verifies(tmp_path):
    result = json.loads(_write(tmp_path)[1].read_text(encoding="utf-8"))
    assert verify_signed_result(result) is True
    body = {key: value for key, value in result.items() if key != CONSENSUS_KEY}
    assert result["mutual_agreement"]["sha256"] == result_signature(body)
    assert result["mutual_agreement"]["confirmed"] is False, "we have not seen their report"


def test_the_declaration_promises_the_series_length_the_result_reports(tmp_path):
    declaration = json.loads(_write(tmp_path)[0].read_text(encoding="utf-8"))
    assert declaration["num_sub_games"] == NUM_GAMES
    assert declaration["groups"]["group_1"]["group_id"] == OURS
    assert declaration["groups"]["group_1"]["signature"].startswith("sha256:")


def test_a_bundle_missing_its_configs_and_logs_is_refused_not_shipped(tmp_path):
    with pytest.raises(BundleInvalidError) as exc:
        _write(tmp_path, artifacts=False)
    assert "at least one config artifact" in str(exc.value)


def test_confirmed_has_no_default_and_must_be_a_bool(tmp_path):
    write_series(tmp_path, series(alternating()))
    with pytest.raises(TypeError, match="confirmed must be bool"):
        write_series_artifacts(
            tmp_path, load_series(tmp_path, NUM_GAMES), groups=PAIR,
            group_blocks=group_blocks(), scores=SCORES, tie_score=TIE_SCORE,
            terms=TERMS, confirmed="yes",
        )


async def test_the_result_is_sent_with_the_json_attached(tmp_path):
    result = _write(tmp_path)[1]
    fake, builder = fake_transport()
    outcome, receipt = await send_result(
        result, SHIPPED_POLICE, recipient=REHEARSAL_ADDRESS, confirm=True,
        transport_builder=builder,
    )
    assert outcome.sent is True
    assert receipt.message_id
    assert fake.attempts == 1
    attachment = next(
        part for part in fake.parsed_attempt(0).walk() if part.get_filename()
    )
    assert json.loads(attachment.get_payload(decode=True))["game_id"] == \
        f"{PAIR[0]}-vs-{PAIR[1]}"


async def test_a_send_without_an_explicit_confirmation_is_refused(tmp_path):
    result = _write(tmp_path)[1]
    fake, builder = fake_transport()
    with pytest.raises(SendRefusedError, match="irreversible"):
        await send_result(
            result, SHIPPED_POLICE, recipient=REHEARSAL_ADDRESS, confirm=False,
            transport_builder=builder,
        )
    assert fake.attempts == 0, "nothing may reach the transport before the confirmation"
