"""The counted artifacts' filename grammar, and the `links` block that cites it.

Split out of `artifacts.py` for the 150-line rule and re-exported from it, so
callers keep one import site.

    declaration_<game_id>.json      one per match, no _g<NN>
    config_<game_id>_g<NN>.json     one per sub-game, ZERO-PADDED
    log_<game_id>_g<NN>.json        one per sub-game, ZERO-PADDED
    result_<game_id>.json           one per match, no _g<NN>

`game_id` is the SORTED pair (`pursuit.kit.canonical.game_id`), never
self-first: naming a match "<us>-vs-<them>" gives each side a different id, two
sets of filenames, and two reports that cannot be joined at all.
"""

from __future__ import annotations

import re

MATCH_LEVEL = ("declaration", "result")
SUB_GAME_LEVEL = ("config", "log")

#: The kit's parser, verbatim (`tools/check_artifacts.py:37`). `gid` is
#: non-greedy, so a group id ending in `_g<digits>` swallows itself into the
#: sub-game suffix and breaks the grammar — never use one.
NAME_RE = re.compile(r"^(declaration|config|log|result)_(?P<gid>.+?)(?:_g(?P<nn>\d+))?\.json$")

#: The `links` block advertises the per-sub-game kinds as a TEMPLATE, never a
#: real filename — the reference bundle does this too, and a reader must not
#: chase `config_<gid>_g<NN>.json` as a path.
SUB_GAME_TEMPLATE = "<NN>"


def _pad(n: int | str) -> str:
    """Two-digit sub-game suffix; `<NN>` passes through as the link template.

    A bare `_g1` is refused by the kit's checker (`len(nn) >= 2`), so the
    padding is a rule rather than a cosmetic. Raises TypeError for a non-int
    (bool included: `True` would render as `01`) and ValueError below 1.
    """
    if n == SUB_GAME_TEMPLATE:
        return SUB_GAME_TEMPLATE
    if not isinstance(n, int) or isinstance(n, bool):
        raise TypeError(f"sub-game number must be int, got {type(n).__name__!r}")
    if n < 1:
        raise ValueError(f"sub-game number must be >= 1, got {n}")
    return f"{n:02d}"


def declaration_name(game_id: str) -> str:
    """`declaration_<game_id>.json`."""
    return f"declaration_{game_id}.json"


def result_name(game_id: str) -> str:
    """`result_<game_id>.json`."""
    return f"result_{game_id}.json"


def config_name(game_id: str, n: int | str) -> str:
    """`config_<game_id>_g<NN>.json`, zero-padded to two digits."""
    return f"config_{game_id}_g{_pad(n)}.json"


def log_name(game_id: str, n: int | str) -> str:
    """`log_<game_id>_g<NN>.json`, zero-padded to two digits."""
    return f"log_{game_id}_g{_pad(n)}.json"


def parse_artifact_name(name: str) -> tuple[str, str, str | None]:
    """Split an artifact filename into `(kind, game_id, nn)`.

    `nn` is the RAW suffix text (`"01"`, `"001"`, `"1"`), or None for a
    match-level file — raw because its zero-padding is itself a check, which an
    `int` would silently discard. Raises ValueError for a name outside the
    grammar; the caller decides whether that is a stray file or a violation.
    """
    match = NAME_RE.match(name)
    if match is None:
        raise ValueError(f"{name!r} is not an artifact filename (kit App. F table 20 grammar)")
    return match.group(1), match.group("gid"), match.group("nn")


def links_block(game_id: str, github: dict | None = None) -> dict:
    """The `links` block every artifact carries, identical in all of them.

    `github` (rule 49) is how a grader reaches the declaration, configs and logs
    the emailed result names — omitted, never invented, when no repo map is
    configured.
    """
    links = {
        "declaration": declaration_name(game_id),
        "config": config_name(game_id, SUB_GAME_TEMPLATE),
        "log": log_name(game_id, SUB_GAME_TEMPLATE),
        "result": result_name(game_id),
    }
    if github is not None:
        links["github"] = github
    return links
