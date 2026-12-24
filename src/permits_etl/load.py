"""Load: put the final table in a DuckDB database, and check it with SQL.

Every check is a file in ``checks/``. It asks for the rows that are wrong, so no rows means it
passed. Reads ``data/curated/permits.parquet``, and writes::

    data/permits.duckdb
"""

import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import duckdb

from permits_etl.extract import verify_snapshot
from permits_etl.stage import latest_snapshot

log = logging.getLogger(__name__)

CHECKS = Path(__file__).with_name("checks")


class LoadError(RuntimeError):
    """The database couldn't be made."""


@dataclass(frozen=True)
class Check:
    """One check, and the rows that it found wrong."""

    name: str
    question: str
    problems: list[tuple[Any, ...]]

    @property
    def passed(self) -> bool:
        """A check passes when it finds nothing wrong."""
        return not self.problems


@dataclass(frozen=True)
class Database:
    """The database on disk, and the results of its checks."""

    path: Path
    rows: int
    checks: list[Check]

    @property
    def passed(self) -> bool:
        """Say whether every check passed."""
        return all(check.passed for check in self.checks)


def load(data_dir: Path, today: date | None = None) -> Database:
    """Build the database from the final table, and run every check on it.

    The database is saved even if a check fails, so that you can look for the reason.

    Args:
        data_dir: The folder that holds all pipeline data, usually ``data``.
        today: The date used to decide how old the data is. By default, today in UTC.

    Raises:
        LoadError: If there's no final table, or the database can't be written.
    """
    source = data_dir / "curated" / "permits.parquet"
    if not source.exists():
        raise LoadError("There is no final table yet. Run `curate` first.")
    # This also stops if a downloaded file was changed or damaged.
    manifest = verify_snapshot(latest_snapshot(data_dir))

    # Always start from an empty database, so nothing old can stay behind.
    path = data_dir / "permits.duckdb"
    partial = path.with_name(f".partial-{path.name}")
    partial.unlink(missing_ok=True)
    with duckdb.connect(partial) as database:
        _add_map_functions(database)
        database.execute(
            "CREATE TABLE permits AS SELECT * FROM read_parquet(?)", [source.as_posix()]
        )
        _add_snapshot(database, manifest, today or datetime.now(UTC).date())
        rows = database.execute("SELECT count(*) FROM permits").fetchone()[0]
        checks = run_checks(database)
    try:
        partial.replace(path)
    except PermissionError as error:
        raise LoadError(f"{path} is open in another program. Close it and try again.") from error
    log.info("Loaded: %s permits: %s", f"{rows:,}", path)
    return Database(path, rows, checks)


def run_checks(database: duckdb.DuckDBPyConnection) -> list[Check]:
    """Run every SQL file in the checks folder, in alphabetical order."""
    checks = []
    for file in sorted(CHECKS.glob("*.sql")):
        sql = file.read_text(encoding="utf-8")
        question = sql.splitlines()[0].removeprefix("-- ")
        checks.append(Check(file.stem, question, database.execute(sql).fetchall()))
    if not checks:
        raise LoadError(f"There are no checks in {CHECKS}.")
    return checks


def _add_map_functions(database: duckdb.DuckDBPyConnection) -> None:
    # DuckDB downloads its own map add-on the first time, and then keeps it on this computer.
    try:
        database.execute("INSTALL spatial")
        database.execute("LOAD spatial")
    except duckdb.Error as error:
        raise LoadError(f"DuckDB couldn't get its map add-on: {error}") from error


def _add_snapshot(
    database: duckdb.DuckDBPyConnection, manifest: dict[str, Any], today: date
) -> None:
    """Add a table with one row about the download, so that the checks can use it."""
    permits = manifest["permits"]
    database.execute(
        """
        CREATE TABLE snapshot AS SELECT
            ?::DATE AS snapshot_date,
            ?::DATE AS city_updated_on,
            ?::DATE AS checked_on,
            ?::BIGINT AS permits_downloaded
        """,
        [
            manifest["snapshot_date"],
            datetime.fromisoformat(permits["source_updated_at"]).date(),
            today,
            permits["rows"],
        ],
    )
