"""Working copies of the pinned pairing bundle, and the mutations we break it with.

Not named `test_*`, so pytest collects nothing from it -- the `gmail_fixtures.py`
precedent. The bundle itself is third-party and copied verbatim; see
`fixtures/pairing-artifacts/README.md` for the attribution.

EVERY MUTATION IS SURGICAL. A bundle is a web of derived numbers, so a careless
edit fails six checks at once and proves only that something is wrong. Each
helper below repairs the aggregates its edit disturbs, leaving exactly the one
defect the test is about -- which is also the shape a real mistake takes.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "pairing-artifacts"
GROUPS = ("team-aleph", "team-bet")
GAME_ID = "team-aleph-vs-team-bet"
RESULT = f"result_{GAME_ID}.json"
DECLARATION = f"declaration_{GAME_ID}.json"
FIRST_CONFIG = f"config_{GAME_ID}_g01.json"


def copy_bundle(destination: Path) -> Path:
    """A writable copy of the pinned bundle's fourteen artifacts."""
    destination.mkdir(parents=True, exist_ok=True)
    for path in FIXTURE_DIR.glob("*.json"):
        shutil.copy(path, destination / path.name)
    return destination


def load(directory: Path, name: str) -> dict:
    return json.loads((directory / name).read_text(encoding="utf-8"))


def store(directory: Path, name: str, doc: dict) -> None:
    (directory / name).write_text(
        json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )


def edit_result(directory: Path, mutate) -> dict:
    """Apply *mutate* to the result document in place and write it back."""
    doc = load(directory, RESULT)
    mutate(doc)
    store(directory, RESULT, doc)
    return doc


def signed_terms(directory: Path | None = None) -> dict:
    """The bundle's own flat 14-key terms, as a `--terms` argument would carry."""
    return load(directory or FIXTURE_DIR, FIRST_CONFIG)["terms"]


def zero_first_row(doc: dict) -> None:
    """Zero sub-game 1 but LEAVE ITS `tie` FLAG TRUE, repairing every aggregate.

    A zeroed row is a sanction (timeout, technical loss, tamper forfeit) and is
    credited to nobody, so calling it a tie claims a level game that never
    happened. Every derived number is corrected here, which is exactly why the
    flag alone is worth a check: nothing else in the file contradicts it.
    """
    first, rest = doc["sub_games"][0], doc["sub_games"][1:]
    first["score"] = dict.fromkeys(GROUPS, 0)
    first["result"] = "timeout"
    first["tie"] = True
    first["winner_group"] = None
    final = doc["final_result"]
    final["total_score"] = {
        group: sum(row["score"][group] for row in rest) for group in GROUPS
    }
    final["sub_games_won"] = {
        group: sum(1 for row in rest if row["winner_group"] == group) for group in GROUPS
    }
    final["ties"] = 0


def level_series(doc: dict, award: int) -> None:
    """Make the series a genuine tie declaring the App. F award on each side."""
    for row in doc["sub_games"]:
        row["score"] = dict.fromkeys(GROUPS, 5)
        row["result"] = "survival"
        row["tie"] = True
        row["winner_group"] = None
    total = 5 * len(doc["sub_games"]) + award
    doc["final_result"].update({
        "total_score": dict.fromkeys(GROUPS, total),
        "sub_games_won": dict.fromkeys(GROUPS, 0),
        "ties": len(doc["sub_games"]),
        "winner_group": None,
        "series_tie": True,
        "diversity_reward_applied": dict.fromkeys(GROUPS, False),
    })
