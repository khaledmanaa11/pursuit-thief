"""`scripts/kit_report.py`: what it refuses, what it sends, what it records.

THE CONFIG DIRECTORY IS A COPY, ALWAYS. The ledger this script appends to lives
beside the role's other counters, and `tests/_shipped_config_guard.py` makes a
test that writes the real `config/` tree fail loudly -- the games-played number
under rules 37-38 is not something a test run may touch. Every case here points
`--config-dir` at a `tmp_path` copy.

THE LEDGER ROW COMES AFTER THE SEND. A series whose report never left the
machine still owes one, and re-running the script must not append a second row
for the same game: rule 52 allows one counted series per opponent, and the
ledger's bound is what enforces it.

Nothing here reaches Gmail: the transport is the same fake `test_live_send.py`
drives, injected through the seam `main` takes for exactly this purpose.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

import kit_report  # noqa: E402
import live_send  # noqa: E402

from pursuit.services.reporting.league_ledger import (  # noqa: E402
    LEDGER_FILENAME,
    entries,
    read_ledger,
)
from tests.unit.kit.report_fixtures import (  # noqa: E402
    OURS,
    SHIPPED_POLICE,
    THEIRS,
    alternating,
    fake_transport,
    series,
    write_series,
)

REHEARSAL_ADDRESS = "rehearsal@example.test"


def _setup(tmp_path, outcomes=None):
    """A config directory copy and a played series, both under tmp_path."""
    config_dir = tmp_path / "config-police"
    shutil.copytree(SHIPPED_POLICE, config_dir)
    series_dir = write_series(tmp_path / "series", series(outcomes or alternating()))
    return config_dir, series_dir


def _argv(config_dir, series_dir, *extra):
    return [
        "--series-dir", str(series_dir), "--config-dir", str(config_dir),
        "--recipient", REHEARSAL_ADDRESS, *extra,
    ]


def test_the_recipient_rule_is_the_one_live_send_already_owns():
    """One implementation of "who may this reach", not a second one here."""
    assert kit_report.resolve_recipient is live_send.resolve_recipient
    assert kit_report.MANDATORY_TOKEN == live_send.MANDATORY_TOKEN


def test_a_clean_run_sends_once_and_records_the_series(tmp_path, capsys):
    config_dir, series_dir = _setup(tmp_path)
    fake, builder = fake_transport()
    code = kit_report.main(
        _argv(config_dir, series_dir, "--confirm-live-send", "--unscored"),
        transport_builder=builder,
    )
    assert code == 0
    assert fake.attempts == 1
    printed = capsys.readouterr().out
    assert "REHEARSAL" in printed and REHEARSAL_ADDRESS in printed
    assert "message accepted by Gmail, id=" in printed
    row = entries(read_ledger(config_dir))[0]
    assert row["opponent"] == THEIRS
    assert row["scored"] is False
    assert row["outcome"] == "win"
    assert row["game_id"] == f"{OURS}-vs-{THEIRS}"
    assert row["commit_hash"].startswith("a1ef")


def test_the_bundle_it_mails_is_the_one_it_wrote(tmp_path):
    config_dir, series_dir = _setup(tmp_path)
    fake, builder = fake_transport()
    kit_report.main(
        _argv(config_dir, series_dir, "--confirm-live-send", "--scored"),
        transport_builder=builder,
    )
    result = json.loads(
        (series_dir / f"result_{OURS}-vs-{THEIRS}.json").read_text(encoding="utf-8")
    )
    attachment = next(
        part for part in fake.parsed_attempt(0).walk() if part.get_filename()
    )
    sent = json.loads(attachment.get_payload(decode=True))
    assert sent["game_uid"] == result["game_uid"]
    assert sent["final_result"] == result["final_result"]


def test_a_tied_series_records_a_tie(tmp_path):
    config_dir, series_dir = _setup(tmp_path, ["capture"] * 6)
    _, builder = fake_transport()
    kit_report.main(
        _argv(config_dir, series_dir, "--confirm-live-send", "--unscored"),
        transport_builder=builder,
    )
    assert entries(read_ledger(config_dir))[0]["outcome"] == "tie"


def test_without_the_confirmation_nothing_is_written_or_sent(tmp_path, capsys):
    config_dir, series_dir = _setup(tmp_path)
    fake, builder = fake_transport()
    code = kit_report.main(_argv(config_dir, series_dir, "--scored"), transport_builder=builder)
    assert code == 2
    assert "refusing" in capsys.readouterr().err
    assert fake.attempts == 0
    assert not list(series_dir.glob("result_*.json"))


def test_the_counted_posture_must_be_stated(tmp_path):
    """`--scored`/`--unscored` has no default: rule 52's bound is not dodged by omission."""
    config_dir, series_dir = _setup(tmp_path)
    with pytest.raises(SystemExit) as exc:
        kit_report.main(_argv(config_dir, series_dir, "--confirm-live-send"))
    assert exc.value.code == 2


def test_a_recipient_that_is_not_an_address_is_refused(tmp_path, capsys):
    config_dir, series_dir = _setup(tmp_path)
    code = kit_report.main([
        "--series-dir", str(series_dir), "--config-dir", str(config_dir),
        "--recipient", "not-an-address", "--confirm-live-send", "--unscored",
    ])
    assert code == 2
    assert "must be an email address" in capsys.readouterr().err


def test_an_opponent_code_that_contradicts_the_summaries_is_refused(tmp_path):
    config_dir, series_dir = _setup(tmp_path)
    with pytest.raises(ValueError, match="disagrees with the summaries"):
        kit_report.main(_argv(
            config_dir, series_dir, "--confirm-live-send", "--unscored",
            "--opponent-code", "someone-else",
        ))


def test_a_refused_send_leaves_no_ledger_row(tmp_path, monkeypatch, capsys):
    config_dir, series_dir = _setup(tmp_path)

    class _Refused:
        sent = False
        refusal = "quota exhausted"

    async def _never_sent(*_args, **_kwargs):
        return _Refused(), None

    monkeypatch.setattr(kit_report, "send_result", _never_sent)
    code = kit_report.main(_argv(config_dir, series_dir, "--confirm-live-send", "--scored"))
    assert code == 1
    assert "NOT SENT" in capsys.readouterr().err
    assert not (config_dir / LEDGER_FILENAME).exists()
