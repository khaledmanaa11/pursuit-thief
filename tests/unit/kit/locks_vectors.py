"""Locate a kit conformance vector, whoever copied it into the tree.

Kept beside the tests, and named for its two callers, rather than in a shared
``conftest.py``: the lock tests split across two modules for the 150-line rule and need one
loader between them, without claiming a filename every other kit test module also wants.

Lookup order:

1. ``tests/unit/kit/vectors/<name>`` -- the committed copy, which is the normal case;
2. ``$PURSUIT_KIT_VECTORS/<name>`` -- an out-of-tree checkout of the interop kit, so a
   vector that has not yet been copied in can still be asserted rather than skipped.

A missing vector raises ``FileNotFoundError`` naming both places it looked. It is never
skipped: a silently skipped conformance vector is a hash we did not check, and the whole
point of the fixtures is that the opponent re-hashes what we send.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

VECTOR_DIR = Path(__file__).parent / "vectors"
ENV_VAR = "PURSUIT_KIT_VECTORS"


def vector_path(name: str) -> Path:
    """The path of vector file *name*, preferring the committed copy."""
    local = VECTOR_DIR / name
    if local.is_file():
        return local
    fallback = os.environ.get(ENV_VAR)
    if fallback:
        candidate = Path(fallback) / name
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(
        f"kit vector {name!r} not found at {local} nor under ${ENV_VAR}={fallback!r}"
    )


def load_vector(name: str) -> dict:
    """Parse vector file *name* as UTF-8 JSON (the fixtures carry non-ASCII prose)."""
    return json.loads(vector_path(name).read_text(encoding="utf-8"))
