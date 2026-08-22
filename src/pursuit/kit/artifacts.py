"""The four counted submission artifacts: the writers.

Shapes are the kit's `examples/pairing-artifacts/` bundle, key for key (fact
sheet C §§1-2); a copy of that bundle is pinned as a fixture and the tests
write against it. The filename grammar lives in `artifact_names` and is
re-exported here, so callers have one import site.

All four files carry ONE `game_uid`, and that uid is the only key joining our
report to our own sealed logs and to the opponent's report. Two counted reports
naming one match by two uids are contradictory and score 0 for BOTH teams
(App. E rule 35), so nothing here derives a uid: it is passed in, from
`pursuit.kit.canonical.game_uid` over the flat 14-key terms.

Three things this module deliberately does NOT default:

  * `league` — the machine-readable counted/uncounted marker (rule 52). A
    default would be a posture claim, and an armed field in an uncounted run is
    a false declaration under rules 37-38. Omitted entirely when not given.
  * `timezone`, `github`, `started_at`, `max_tokens_per_game` — configured
    values, absent rather than invented.
  * `final_result` and `mutual_agreement` — derived by the caller from the rows
    and signed by `pursuit.kit.consensus`.

Bytes: `indent=2`, `ensure_ascii=False`, one trailing newline, and an EXPLICIT
`newline="\\n"` — Windows' default translation would emit CRLF, which changes
the file every other platform reads. The EMAILED report is not this file: it is
the compact canonical bytes (SPEC §2), i.e. `canonical_bytes(doc)`.
"""

from __future__ import annotations

import json
from pathlib import Path

from pursuit.kit.artifact_names import (
    MATCH_LEVEL,
    NAME_RE,
    SUB_GAME_LEVEL,
    SUB_GAME_TEMPLATE,
    config_name,
    declaration_name,
    links_block,
    log_name,
    parse_artifact_name,
    result_name,
)
from pursuit.kit.artifact_schema import (
    CONFIG_SCHEMA,
    DECLARATION_SCHEMA,
    LOG_SCHEMA,
    RESULT_SCHEMA,
)
from pursuit.kit.canonical import canonical_hash

__all__ = [
    "MATCH_LEVEL", "NAME_RE", "SCHEMA_VERSION", "SUB_GAME_LEVEL", "SUB_GAME_TEMPLATE",
    "ArtifactSet", "config_name", "declaration_name", "links_block", "log_name",
    "parse_artifact_name", "result_name",
]

SCHEMA_VERSION = "1.1"


def _put(doc: dict, key: str, value: object) -> None:
    """Set `doc[key]` only when *value* was supplied — absent, never invented."""
    if value is not None:
        doc[key] = value


class ArtifactSet:
    """Writes one match's four artifact kinds into a flat directory.

    One directory per match, top level only: the kit's checker reads exactly one
    flat directory by design, and sweeping subdirectories reads an archived
    series as a live dispute.
    """

    def __init__(self, out_dir: Path | str, game_id: str, game_uid: str, *,
                 league: dict | None = None, timezone: str | None = None,
                 github: dict | None = None) -> None:
        self.dir = Path(out_dir)
        self.game_id = game_id
        self.game_uid = game_uid
        self.league = league
        self.timezone = timezone
        self.links = links_block(game_id, github)

    def _base(self, schema: str) -> dict:
        doc = {"_schema": schema, "schema_version": SCHEMA_VERSION,
               "game_id": self.game_id, "game_uid": self.game_uid, "links": self.links}
        _put(doc, "league", self.league)
        return doc

    def _write(self, name: str, doc: dict) -> Path:
        self.dir.mkdir(parents=True, exist_ok=True)
        path = self.dir / name
        path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n",
                        encoding="utf-8", newline="\n")
        return path

    def declaration(self, groups: list[dict], num_games: int, *,
                    started_at: str | None = None,
                    max_tokens_per_game: int | None = None) -> Path:
        """Write the pre-game declaration. *groups* is `[group_1, group_2]`.

        Blocks are written as given: seal each with
        `artifact_schema.sign_group_block` first. `num_games` is the PROMISED
        series length, and a result later reporting fewer is the dropped-game
        shape neither file can show alone.
        """
        if len(groups) != 2:
            raise ValueError(f"a declaration names exactly two groups, got {len(groups)}")
        doc = {**self._base(DECLARATION_SCHEMA),
               "declaration_type": "pre_game_declaration", "report_type": "declaration"}
        _put(doc, "timezone", self.timezone)
        _put(doc, "game_started_at", started_at)
        doc["num_sub_games"] = num_games
        _put(doc, "max_tokens_per_game", max_tokens_per_game)
        doc["groups"] = {"group_1": groups[0], "group_2": groups[1]}
        return self._write(declaration_name(self.game_id), doc)

    def config(self, n: int, terms: dict) -> Path:
        """Write one sub-game config: the flat terms inline plus their digest.

        `config_sha256` is the COMPACT canonical hash of `terms` alone — not the
        agreement signature, which binds a nonce and rides the wire.
        """
        doc = {**self._base(CONFIG_SCHEMA), "sub_game_number": n,
               "terms": terms, "config_sha256": canonical_hash(terms)}
        return self._write(config_name(self.game_id, n), doc)

    def log(self, n: int, summary: dict, records: list[dict], opponent: list[dict]) -> Path:
        """Write one sub-game log: both sealed chains, ours and the opponent's.

        `opponent_records` is not decoration: a log carrying only our own half is
        half a file certified with the other half open on the desk, and a
        verifier re-hashes both.
        """
        doc = {**self._base(LOG_SCHEMA), "sub_game_number": n, "summary": summary,
               "records": list(records), "opponent_records": list(opponent)}
        return self._write(log_name(self.game_id, n), doc)

    def result(self, groups: list, sub_games: list[dict], final: dict, *,
               mutual: dict | None = None) -> Path:
        """Write the series result. *groups* is the two group ids (or blocks).

        `final` is the complete `final_result` — the aggregate DERIVED from the
        rows plus the league fields — and `mutual` the settlement block from
        `pursuit.kit.consensus.mutual_agreement`, omitted when this side cannot
        yet settle.
        """
        doc = {**self._base(RESULT_SCHEMA), "report_type": "final_game_result"}
        _put(doc, "timezone", self.timezone)
        doc["groups"] = [g["group_id"] if isinstance(g, dict) else g for g in groups]
        doc["num_sub_games"] = len(sub_games)
        doc["sub_games"] = list(sub_games)
        doc["final_result"] = final
        _put(doc, "mutual_agreement", mutual)
        return self._write(result_name(self.game_id), doc)
