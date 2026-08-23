"""The series report: summaries in, a checked artifact bundle out, one email.

THE ORDER IS THE SAFETY. Load every sub-game summary or refuse (a short series
is never assembled). Derive the rows and the aggregate from those summaries.
Write the declaration and the result through `ArtifactSet`, sign the result's
settlement digest, and then run OUR OWN COPY OF THE OPPONENT'S CHECKER over the
directory. Only a bundle that passes `validate_bundle` clean is offered to the
sender, because the first time a counted report is checked must not be by the
person grading it.

This module is the one import site for that pipeline; the pieces live in
`report_summary` (the sub-game files and the completeness refusal),
`report_assemble` (rows and the aggregate) and `report_write` (the artifacts
and the check). What is defined HERE is the send, and only the send.

THE SENDER IS IMPORTED LAZILY, ON PURPOSE. `scripts/live_send_core` holds the
only path in this project that can put a real message on the wire, and it lives
outside `src/` so the game path cannot reach it. Importing it at call time
keeps `import pursuit.kit.report` free of Gmail entirely: a module that merely
assembles a report can never, by accident, become one that sends it.

NOTHING HERE DECLARES A LEAGUE POSTURE. `games_played_including_this`,
`first_meeting_between_groups` and `diversity_reward_applied` are claims about
counted play under App. E rules 37-38, and `mutual_agreement.confirmed` is a
claim about the OPPONENT's bytes. They are the caller's to state, and this
module defaults none of them.
"""

from __future__ import annotations

import importlib
import json
from pathlib import Path

from pursuit.kit.report_summary import (
    IncompleteSeries,
    UnsettledSubGameError,
    load_series,
    series_commit,
    summary_name,
)
from pursuit.kit.report_write import (
    BundleInvalidError,
    assemble_result,
    played_terms,
    write_series_artifacts,
)

__all__ = [
    "BundleInvalidError",
    "IncompleteSeries",
    "SendRefusedError",
    "UnsettledSubGameError",
    "assemble_result",
    "load_series",
    "played_terms",
    "send_result",
    "series_commit",
    "summary_name",
    "write_series_artifacts",
]

#: The operator tool that owns every live transmission. Imported by name at
#: call time -- see the module docstring for why it is not a normal import.
LIVE_SEND_MODULE = "live_send_core"


class SendRefusedError(RuntimeError):
    """A live send was asked for without the explicit confirmation it requires."""


def _live_send_core():
    """Import the operator's live-send machinery, or say how to reach it."""
    try:
        return importlib.import_module(LIVE_SEND_MODULE)
    except ImportError as exc:  # pragma: no cover - depends on sys.path, not on logic
        raise RuntimeError(
            f"{LIVE_SEND_MODULE} is not importable. It lives in scripts/, outside the "
            f"package, so the game path cannot reach it: run this through "
            f"scripts/kit_report.py, which puts scripts/ on the path"
        ) from exc


async def send_result(
    result_path: Path | str,
    config_dir: Path | str,
    *,
    recipient: str,
    confirm: bool,
    transport_builder=None,
):
    """Send one written result through the shipped reporting chain.

    Returns `(outcome, receipt)`; the receipt carries the Gmail message id and
    is None when nothing was accepted. `recipient` is already resolved -- the
    `mandatory` token is a CLI affordance and is expanded there, so no library
    call can address the lecturer by defaulting.

    Raises
    ------
    SendRefusedError
        Unless `confirm` is exactly True. This transmits a real message and
        cannot be undone.
    """
    if confirm is not True:
        raise SendRefusedError(
            "refusing to send: confirm must be exactly True. A live send is irreversible "
            "and a wrong counted report zeroes both teams (App. E rule 35)"
        )
    core = _live_send_core()
    report = json.loads(Path(result_path).read_text(encoding="utf-8"))
    extra = {} if transport_builder is None else {"transport_builder": transport_builder}
    return await core.send_once(
        report,
        core.live_params(config_dir),
        recipient=recipient,
        work_dir=Path(result_path).parent,
        **extra,
    )
