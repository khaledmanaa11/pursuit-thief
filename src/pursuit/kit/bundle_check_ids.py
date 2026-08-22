"""Set composition, filename grammar, and the ids that join a bundle together.

Ported from `tools/check_artifacts.py`'s first four sections (fact sheet C
§7.1). The `game_uid` checks are the ones that matter most: that uid is the
only key joining our report to our own sealed logs AND to the opponent's
report, and two counted reports naming one match by two uids score 0 for BOTH
teams (App. E rule 35).

THERE ARE TWO WAYS TO GET THE UID WRONG and only one of them is loud. A
minted or copy-pasted uid disagrees with its own siblings and
`check_ids` sees it. A uid derived from the WRONG INPUT -- a whole config
rather than the flat 14-key negotiated terms -- is perfectly deterministic,
identical in all four files, joins them to each other correctly, and fails
only against the opponent. Only `check_derivation` catches that one, which is
why `validate_bundle` re-derives rather than merely comparing.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from pursuit.kit.artifact_names import MATCH_LEVEL, SUB_GAME_LEVEL, parse_artifact_name
from pursuit.kit.bundle_report import Report
from pursuit.kit.canonical import game_id as derive_game_id
from pursuit.kit.canonical import game_uid as derive_game_uid
from pursuit.kit.kit_config_fields import TERMS_KEYS

__all__ = ["Artifact", "check_composition", "check_derivation", "check_ids", "group_ids"]

#: The minimum width of a sub-game suffix. A bare `_g1` is refused: the kit's
#: parser accepts it and its checker then fails the padding rule, so an
#: unpadded file is a bundle nobody can join, not a cosmetic difference.
MIN_SUFFIX_WIDTH = 2


@dataclass(frozen=True)
class Artifact:
    """One parsed artifact file: its name, kind, raw `_g<NN>` suffix and body.

    `nn` stays RAW text because its zero-padding is itself a check, which an
    `int` would silently discard.
    """

    name: str
    kind: str
    nn: str | None
    data: dict


def group_ids(declaration: dict) -> list[str]:
    """The two group ids, from either shape of a `groups` block.

    The declaration uses `{"group_1": {...}, "group_2": {...}}` and the result
    a list; the kit accepts both deliberately, because neither is wrong and
    refusing a shape the book permits would make the checker the broken thing.
    """
    groups = declaration.get("groups")
    blocks = list(groups.values()) if isinstance(groups, dict) else (groups or [])
    return [b.get("group_id") for b in blocks if isinstance(b, dict) and b.get("group_id")]


def check_composition(found: dict[str, list[Artifact]], report: Report) -> None:
    """Exactly one declaration and one result; at least one config and one log."""
    for kind in MATCH_LEVEL:
        report.check(
            len(found[kind]) == 1,
            f"expected exactly one {kind} artifact, found {len(found[kind])}",
        )
    for kind in SUB_GAME_LEVEL:
        report.check(
            len(found[kind]) >= 1,
            f"expected at least one {kind} artifact, found none (this checker reads ONE "
            f"FLAT directory; sub-directories are archives, not part of the set)",
        )


def check_ids(artifacts: list[Artifact], found: dict, report: Report) -> None:
    """Filenames, the id inside each file, and the one uid across all of them."""
    for art in artifacts:
        _, gid, _ = parse_artifact_name(art.name)
        if art.kind in MATCH_LEVEL:
            report.check(art.nn is None, f"{art.name}: a match-level file carries no _g<NN>")
        else:
            report.check(
                art.nn is not None and len(art.nn) >= MIN_SUFFIX_WIDTH,
                f"{art.name}: a sub-game file needs a zero-padded _g<NN>, got {art.nn!r}",
            )
        report.check(
            gid == art.data.get("game_id"),
            f"{art.name}: the filename says game_id {gid!r}, the file says "
            f"{art.data.get('game_id')!r}",
        )
        if art.nn is not None and "sub_game_number" in art.data:
            report.check(
                art.nn.isdigit() and int(art.nn) == art.data["sub_game_number"],
                f"{art.name}: _g{art.nn} does not match sub_game_number "
                f"{art.data['sub_game_number']!r}",
            )
    _check_shared_ids(artifacts, found, report)


def _check_shared_ids(artifacts: list[Artifact], found: dict, report: Report) -> None:
    """ONE uid, ONE id, a well-formed UUID, and the SORTED pair naming."""
    uids = {a.data.get("game_uid") for a in artifacts}
    report.check(
        len(uids) == 1,
        f"the artifacts carry {len(uids)} different game_uid values "
        f"({sorted(str(u) for u in uids)}); two counted reports naming one match by two "
        f"uids zero BOTH teams (App. E rule 35)",
    )
    uid = artifacts[0].data.get("game_uid")
    try:
        uuid.UUID(str(uid))
    except (ValueError, AttributeError, TypeError):
        report.check(False, f"game_uid is not a well-formed UUID: {uid!r}")
    ids = {a.data.get("game_id") for a in artifacts}
    report.check(
        len(ids) == 1, f"the artifacts carry {len(ids)} different game_id values: "
        f"{sorted(str(i) for i in ids)}"
    )
    if not found["declaration"]:
        return
    gids = group_ids(found["declaration"][0].data)
    if not report.check(len(gids) == 2, f"the declaration must name two group ids, found {gids}"):
        return
    actual = artifacts[0].data.get("game_id")
    report.check(
        actual == derive_game_id(*gids),
        f"game_id must be the SORTED pair {derive_game_id(*gids)!r}, got {actual!r} -- "
        f"self-first naming gives each side a different id and no join at all",
    )


def _inline_terms(artifacts: list[Artifact]) -> dict | None:
    """A bundle's own signed terms, used only when it really is the 14-key set."""
    for art in artifacts:
        candidate = art.data.get("terms")
        if isinstance(candidate, dict) and len(candidate) == len(TERMS_KEYS):
            return candidate
    return None


def check_derivation(
    artifacts: list[Artifact], found: dict, report: Report, terms: dict | None
) -> None:
    """Re-derive the uid from the flat terms and the two group ids.

    Skipped in silence when there is nothing to derive FROM: without terms the
    bundle has only been shown CONSISTENT, which a wrongly-derived uid already
    is. `validate_bundle`'s caller supplies them from its own signed config.
    """
    if not found["declaration"]:
        return
    gids = group_ids(found["declaration"][0].data)
    signed = terms if terms is not None else _inline_terms(artifacts)
    if signed is None or len(gids) != 2:
        return
    uid = artifacts[0].data.get("game_uid")
    derived = derive_game_uid(signed, *gids)
    report.check(
        derived == uid,
        f"game_uid does not DERIVE from the flat terms and {gids}: derived {derived}, "
        f"artifacts carry {uid}",
    )
