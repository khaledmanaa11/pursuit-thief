"""A synthetic series on disk: sub-game summaries plus their config and log files.

Not named `test_*`, so pytest collects nothing from it.

THE TERMS AND THE SCORES ARE NOT INVENTED HERE EITHER. The flat 14-key terms
come from the pinned kit bundle's own config artifact, and the score table from
the shipped `config/police/game_params.json` -- the same two sources the
production path reads, so a test series is scored exactly as a league one is.
"""

from __future__ import annotations

import json
from pathlib import Path

from pursuit.kit.artifacts import ArtifactSet
from pursuit.kit.canonical import game_id as derive_game_id
from pursuit.kit.canonical import game_uid as derive_game_uid
from pursuit.kit.outcome import scores_from, tie_score
from pursuit.kit.report_summary import summary_name
from pursuit.shared.config import load_game_params
from tests.unit.gmail_fixtures import OK_STATUS, FakeGmailTransport
from tests.unit.kit.bundle_fixtures import signed_terms

REPO_ROOT = Path(__file__).resolve().parents[3]
SHIPPED_POLICE = REPO_ROOT / "config" / "police"
OURS = "khm-mn17"
THEIRS = "zz-opponent"
PAIR = (OURS, THEIRS)
TERMS = signed_terms()
GAME_ID = derive_game_id(OURS, THEIRS)
GAME_UID = derive_game_uid(TERMS, OURS, THEIRS)
COMMIT = "a1ef0000c0fc0fc0fc0fc0fc0fc0fc0fc0fc0f5c"
NUM_GAMES = TERMS["num_games"]

_PARAMS = load_game_params(SHIPPED_POLICE / "game_params.json")
SCORES = scores_from(_PARAMS)
TIE_SCORE = tie_score(_PARAMS)

#: The clean two-sided audit exchange: our verdict on their chain, and theirs
#: submitted over ours. Shaped as `AuditResult.to_wire()`.
CLEAN_AUDIT = {"passed": True, "verified_steps": 6, "failed_steps": [], "skipped": False}
NO_AUDIT = {"passed": False, "verified_steps": 0, "failed_steps": [], "skipped": True}


def summary(number: int, outcome: str = "capture", **overrides) -> dict:
    """One sub-game summary, our role alternating with the sub-game number."""
    data = {
        "sub_game_number": number,
        "game_id": GAME_ID,
        "game_uid": GAME_UID,
        "our_group": OURS,
        "opponent_group": THEIRS,
        "our_role": "police" if number % 2 else "thief",
        "outcome": outcome,
        "steps": 6,
        "audit": dict(CLEAN_AUDIT),
        "opponent_audit_present": True,
        "tokens": {"input": 10, "output": 5},
        "records": [],
        "opponent_records_count": 6,
        "note": "",
        "github_commit": COMMIT,
    }
    data.update(overrides)
    return data


def series(outcomes: list[str]) -> list[dict]:
    """A whole series of summaries, one per outcome given."""
    return [summary(number, outcome) for number, outcome in enumerate(outcomes, start=1)]


def alternating(count: int = NUM_GAMES) -> list[str]:
    """Capture when we police, survival when we thieve: a series we win 90-30."""
    return ["capture" if number % 2 else "survival" for number in range(1, count + 1)]


def write_series(directory: Path, summaries: list[dict], *, artifacts: bool = True) -> Path:
    """Write the summaries, and the per-sub-game config and log artifacts.

    The configs and logs exist by the time a report is assembled because each
    is written as its sub-game ends; the reporter only adds the two
    match-level files.
    """
    directory.mkdir(parents=True, exist_ok=True)
    written = ArtifactSet(directory, GAME_ID, GAME_UID)
    for item in summaries:
        number = item["sub_game_number"]
        (directory / summary_name(number)).write_text(
            json.dumps(item, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8", newline="\n",
        )
        if artifacts:
            written.config(number, TERMS)
            written.log(number, {"sub_game_number": number, "result": item["outcome"]},
                        item["records"], [])
    return directory


def group_blocks() -> list[dict]:
    """The declaration's two blocks: ours filled in, theirs only what we know."""
    return [
        {"group_id": OURS, "group_name": OURS, "members": [], "code_version": "1.00",
         "github_commit": COMMIT},
        {"group_id": THEIRS},
    ]


def fake_transport(statuses=(OK_STATUS,)):
    """`(transport, builder)` -- the seam `send_once` takes in place of Gmail.

    Shared by the write and CLI tests rather than copied into both: the second
    copy is where a test starts quietly talking to a different double.
    """
    fake = FakeGmailTransport(statuses=list(statuses))
    return fake, (lambda _params: fake)
