"""Run: do the whole job with one command, in the right order.

Each step needs the file that the step before it made, so a failed step stops the run. Finished
steps have already saved their work, and running again continues from there. The checks don't
need each other, so they all run, and the report is written even when one of them fails.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import requests

from permits_etl.curate import CurateError, curate
from permits_etl.extract import ExtractError, extract
from permits_etl.load import Database, LoadError, load
from permits_etl.report import Report, write_report
from permits_etl.spatial import SpatialError, add_spatial
from permits_etl.stage import StageError, stage

log = logging.getLogger(__name__)

STEPS = ["extract", "stage", "spatial", "curate", "load", "report"]
# Errors that our own steps raise on purpose. Their messages already explain what's wrong.
EXPECTED = (ExtractError, StageError, SpatialError, CurateError, LoadError)


class RunError(RuntimeError):
    """A step failed, so the steps after it didn't run."""


@dataclass(frozen=True)
class Result:
    """A finished run: the checked database and its report."""

    database: Database
    report: Report


def run(
    data_dir: Path, session: requests.Session | None = None, now: datetime | None = None
) -> Result:
    """Run every step in order.

    Args:
        data_dir: The folder that holds all pipeline data, usually ``data``.
        session: The web session to use. Tests pass a fake one.
        now: The current time. Tests pass a fixed one.

    Raises:
        RunError: If a step fails. A failed check isn't an error here: the report shows it.
    """
    now = now or datetime.now(UTC)
    _do("extract", lambda: extract(data_dir, session, now))
    _do("stage", lambda: stage(data_dir))
    _do("spatial", lambda: add_spatial(data_dir))
    _do("curate", lambda: curate(data_dir))
    database = _do("load", lambda: load(data_dir, now.astimezone(UTC).date()))
    report = _do("report", lambda: write_report(data_dir, database))
    return Result(database, report)


def _do(name: str, step: Callable[[], Any]) -> Any:
    """Do one step. If it fails, say which one, why, and what to do next."""
    number = STEPS.index(name) + 1
    log.info("Step %s of %s: %s", number, len(STEPS), name)
    try:
        return step()
    except Exception as error:
        if not isinstance(error, EXPECTED):
            log.exception("This error wasn't expected. The details are for finding the bug:")
        reason = str(error) or type(error).__name__
        message = [f"Step {number} of {len(STEPS)} ({name}) failed: {reason}"]
        if skipped := STEPS[number:]:
            message.append(f"Not run: {', '.join(skipped)}.")
        message.append("Finished steps are saved. Fix the problem and run the same command again.")
        raise RunError("\n".join(message)) from error
