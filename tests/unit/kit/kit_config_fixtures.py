"""A throwaway copy of the shipped `config/<role>/` tree for the kit loader.

Not a `test_*.py` module on purpose (the `league_config_fixtures.py`
precedent): pytest never collects it, so `test_config.py`,
`test_kit_config_read.py` and `test_kit_config_blocks.py` share ONE copy of
the setup.

EVERY CASE RUNS ON A COPY, NEVER ON `config/` ITSELF. `tests/conftest.py`'s
autouse guard (`tests/_shipped_config_guard.py`) already raises on a
`durable_write_json` aimed at the shipped tree, but nothing stops a plain
`Path.write_text`, and these tests exist precisely to write BROKEN kit.json
bodies. So the four companion files are copied into `tmp_path` first and
every mutation lands there; the shipped tree is only ever read.

The bodies are read from the real `config/police/kit.json` rather than
written out as literals here. That is the opposite of `test_budgets.py`'s
choice, and for the opposite reason: that file tests a mapping reader, while
this one tests that THE SHIPPED FILE LOADS -- a kit.json that stopped
matching its loader is the exact failure these tests exist to catch.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from pursuit.kit.kit_config_blocks import COMPANION_FILES

REPO_ROOT = Path(__file__).resolve().parents[3]
SHIPPED = REPO_ROOT / "config"


def shipped_body(role: str = "police") -> dict:
    """The real `config/<role>/kit.json`, parsed. Read-only by construction."""
    return json.loads((SHIPPED / role / "kit.json").read_text(encoding="utf-8"))


def write_kit(directory: Path, body: dict) -> Path:
    """Overwrite `<directory>/kit.json` with *body*."""
    path = directory / "kit.json"
    path.write_text(json.dumps(body), encoding="utf-8")
    return path


def kit_dir(tmp_path: Path, body: dict | None = None, role: str = "police") -> Path:
    """A tmp directory holding all four companion files, kit.json optionally
    replaced by *body*. `security.json`, `game_params.json` and `scent.json`
    are copied UNCHANGED so the cross-check runs against the real numbers."""
    directory = tmp_path / "cfg"
    directory.mkdir(exist_ok=True)
    for name in COMPANION_FILES:
        shutil.copy2(SHIPPED / role / name, directory / name)
    if body is not None:
        write_kit(directory, body)
    return directory


def without(key: str) -> dict:
    """The shipped body with top-level *key* deleted."""
    body = shipped_body()
    body.pop(key)
    return body


def with_value(key: str, value: object) -> dict:
    """The shipped body with top-level *key* set to *value*."""
    body = shipped_body()
    body[key] = value
    return body


def with_term(key: str, value: object) -> dict:
    """The shipped body with `terms[key]` set to *value*."""
    body = shipped_body()
    body["terms"][key] = value
    return body
