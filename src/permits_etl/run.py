"""Run: do the whole job with one command, in the right order.

Each step needs the file that the step before it made, so a failed step stops the run. Finished
steps have already saved their work, and running again continues from there. The checks don't
need each other, so they all run, and the report is written even when one of them fails.

With a bucket, the run also starts with the files in the bucket and saves the new ones there. A
table that failed a check isn't uploaded, so the bucket keeps the last good one.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Any

import requests

from permits_etl.curate import CurateError, curate
from permits_etl.extract import ExtractError, extract
from permits_etl.load import Database, LoadError, load
from permits_etl.report import Report, write_report
from permits_etl.spatial import SpatialError, add_spatial
from permits_etl.stage import StageError, stage
from permits_etl.storage import Bucket, StorageError

log = logging.getLogger(__name__)

STEPS = ["extract", "stage", "spatial", "curate", "load", "report"]
S3_STEPS = ["fetch", "extract", "upload raw", *STEPS[1:], "upload table"]
# Errors that our own steps raise on purpose. Their messages already explain what's wrong.
EXPECTED = (ExtractError, StageError, SpatialError, CurateError, LoadError, StorageError)


class RunError(RuntimeError):
    """A step failed, so the steps after it didn't run."""


@dataclass(frozen=True)
class Result:
    """A finished run: the checked database, its report, and whether the bucket was updated."""

    database: Database
    report: Report
    is_uploaded: bool = False


def run(
    data_dir: Path,
    session: requests.Session | None = None,
    now: datetime | None = None,
    bucket: Bucket | None = None,
) -> Result:
    """Run every step in order.

    Args:
        data_dir: The folder that holds all pipeline data, usually ``data``.
        session: The web session to use. Tests pass a fake one.
        now: The current time. Tests pass a fixed one.
        bucket: Where to keep the files online. ``None`` means only on this computer.

    Raises:
        RunError: If a step fails. A failed check isn't an error here: the report shows it.
    """
    now = now or datetime.now(UTC)
    today = now.astimezone(UTC).date()
    do = partial(_do, S3_STEPS if bucket else STEPS)

    if bucket:
        do("fetch", lambda: bucket.fetch(data_dir, f"snapshot_date={today}"))
    snapshot = do("extract", lambda: extract(data_dir, session, now))
    if bucket:
        # Do this first, so that the download is safe even if a later step fails.
        do("upload raw", lambda: bucket.upload_snapshot(snapshot.folder))
    do("stage", lambda: stage(data_dir))
    do("spatial", lambda: add_spatial(data_dir))
    do("curate", lambda: curate(data_dir))
    database = do("load", lambda: load(data_dir, today))
    report = do("report", lambda: write_report(data_dir, database))
    if bucket and report.passed:
        do("upload table", lambda: bucket.upload_table(data_dir))
        return Result(database, report, is_uploaded=True)
    return Result(database, report)


def _do(steps: list[str], name: str, step: Callable[[], Any]) -> Any:
    """Do one step. If it fails, say which one, why, and what to do next."""
    number = steps.index(name) + 1
    log.info("Step %s of %s: %s", number, len(steps), name)
    try:
        return step()
    except Exception as error:
        if not isinstance(error, EXPECTED):
            log.exception("This error wasn't expected. The details are for finding the bug:")
        reason = str(error) or type(error).__name__
        message = [f"Step {number} of {len(steps)} ({name}) failed: {reason}"]
        if skipped := steps[number:]:
            message.append(f"Not run: {', '.join(skipped)}.")
        message.append("Finished steps are saved. Fix the problem and run the same command again.")
        raise RunError("\n".join(message)) from error
