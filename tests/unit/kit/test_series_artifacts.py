"""`kit/series_artifacts.py` -- the three files one settled sub-game leaves behind.

The load-bearing case is the LAST one: a summary this module writes must be a summary
`kit/report.py` can read, so the round trip is asserted against `report_summary`'s own reader
rather than against a copy of its key list. A drift between the writer and the reader would
otherwise surface as a refused report on league day.
"""

from __future__ import annotations

import json
import re

import pytest

from pursuit.kit.outcome import Outcome, Role
from pursuit.kit.report_summary import SUMMARY_KEYS, read_summary, summary_name
from pursuit.kit.series_artifacts import (
    head_commit,
    log_summary,
    subgame_summary,
    token_columns,
    write_sub_game,
)
from tests.unit.kit.series_fakes import COMMIT, FIRST, SECOND
from tests.unit.kit.turn_fakes import TERMS

GAME_ID = f"{FIRST}-vs-{SECOND}"
GAME_UID = "1e73c318-5b29-4a7b-1c60-ecb8286265f0"
CLEAN = {"passed": True, "verified_steps": 6, "failed_steps": [], "skipped": False}
RECORD = {"payload": {"step": 1}, "nonce": "0" * 32, "commit": "a" * 64}


def a_summary(**overrides) -> dict:
    data = {
        "n": 1, "game_id": GAME_ID, "game_uid": GAME_UID, "our_group": FIRST,
        "opponent_group": SECOND, "role": Role.POLICE, "outcome": Outcome.CAPTURE,
        "steps": 6, "audit": dict(CLEAN), "opponent_audit_present": True,
        "tokens": {"input": 10, "output": 5}, "records": [dict(RECORD)],
        "opponent_records_count": 7, "note": "", "github_commit": COMMIT,
    }
    data.update(overrides)
    return subgame_summary(**data)


def test_head_commit_reads_this_working_trees_hash():
    assert re.fullmatch(r"[0-9a-f]{40}", head_commit())


def test_token_columns_maps_the_gatekeepers_counters_to_the_row_names():
    assert token_columns({"input_tokens": 12, "output_tokens": 3}) == {"input": 12, "output": 3}
    assert token_columns({}) == {"input": 0, "output": 0}
    assert token_columns({"input_tokens": None}) == {"input": 0, "output": 0}


def test_token_columns_refuses_something_that_is_not_a_usage_report():
    with pytest.raises(TypeError, match="token usage"):
        token_columns(42)


def test_a_summary_carries_every_key_the_reporter_requires():
    summary = a_summary()
    assert not [key for key in SUMMARY_KEYS if key not in summary]
    assert summary["our_role"] == "police" and summary["outcome"] == "capture"


def test_a_summary_omits_a_commit_it_was_not_given():
    assert "github_commit" not in a_summary(github_commit=None)


def test_a_summary_refuses_an_outcome_that_is_not_one():
    with pytest.raises(ValueError):
        a_summary(outcome="nearly_won")


def test_the_log_block_states_the_settled_outcome_not_the_played_one():
    """The summary keeps the played outcome so the reporter can re-derive settlement."""
    summary = a_summary()
    block = log_summary(summary, Outcome.TAMPER_FORFEIT)
    assert block["result"] == "tamper_forfeit" and summary["outcome"] == "capture"
    assert block["group_id"] == FIRST and block["sub_game_number"] == 1


def test_write_sub_game_lays_down_the_three_files_the_reporter_expects(tmp_path):
    summary, config, log = write_sub_game(
        tmp_path, a_summary(), settled=Outcome.CAPTURE, terms=TERMS.terms_dict(),
        opponent_records=[dict(RECORD)])
    assert summary.name == summary_name(1)
    assert config.name == f"config_{GAME_ID}_g01.json"
    assert log.name == f"log_{GAME_ID}_g01.json"
    body = json.loads(log.read_text(encoding="utf-8"))
    assert body["records"] and body["opponent_records"] and body["game_uid"] == GAME_UID


def test_a_written_summary_is_one_the_reporter_can_read_back(tmp_path):
    write_sub_game(tmp_path, a_summary(), settled=Outcome.CAPTURE, terms=TERMS.terms_dict(),
                   opponent_records=[])
    read = read_summary(tmp_path / summary_name(1), 1)
    assert read["game_uid"] == GAME_UID and read["opponent_audit_present"] is True


def test_the_reporter_refuses_a_summary_written_under_the_wrong_number(tmp_path):
    """The error case: a file that numbers itself differently is never quietly accepted."""
    write_sub_game(tmp_path, a_summary(), settled=Outcome.CAPTURE, terms=TERMS.terms_dict(),
                   opponent_records=[])
    with pytest.raises(ValueError, match="numbers itself"):
        read_summary(tmp_path / summary_name(1), 2)
