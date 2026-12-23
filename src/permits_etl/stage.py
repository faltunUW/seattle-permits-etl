"""Stage: turn the raw text into one tidy table with clear names and real types.

Every permit is kept. This step changes how a value is written, never what it says: a date from
1900 is still a date from 1900 afterwards. Judging the values is the job of the next step.

Reads one raw snapshot and writes::

    data/staging/snapshot_date=2026-12-22/permits.parquet
"""

import hashlib
import json
import logging
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from permits_etl.extract import verify_snapshot

log = logging.getLogger(__name__)

# The kinds of value we store, and the exact type each one gets in the file.
TYPES = {
    "text": pa.string(),
    "integer": pa.int64(),
    "decimal": pa.float64(),
    "date": pa.date32(),
    "yes_no": pa.bool_(),
}

# Every column in the source: its name there, its new name, and its kind.
COLUMNS = [
    ("permitnum", "permit_num", "text"),
    ("permitclass", "permit_class", "text"),
    ("permitclassmapped", "permit_class_mapped", "text"),
    ("permittypemapped", "permit_type_mapped", "text"),
    ("permittypedesc", "permit_type_desc", "text"),
    ("description", "description", "text"),
    ("housingunits", "housing_units", "integer"),
    ("housingunitsremoved", "housing_units_removed", "integer"),
    ("housingunitsadded", "housing_units_added", "integer"),
    ("estprojectcost", "est_project_cost", "decimal"),
    ("applieddate", "applied_date", "date"),
    ("issueddate", "issued_date", "date"),
    ("expiresdate", "expires_date", "date"),
    ("completeddate", "completed_date", "date"),
    ("statuscurrent", "status_current", "text"),
    ("relatedmup", "related_mup", "text"),
    ("originaladdress1", "original_address", "text"),
    ("originalcity", "original_city", "text"),
    ("originalstate", "original_state", "text"),
    ("originalzip", "original_zip", "text"),  # text, because a zip code isn't an amount
    ("contractorcompanyname", "contractor_company_name", "text"),
    ("link", "link", "text"),
    ("latitude", "latitude", "decimal"),
    ("longitude", "longitude", "decimal"),
    ("totaldaysplanreview", "total_days_plan_review", "integer"),
    ("daysinitialplanreview", "days_initial_plan_review", "integer"),
    ("daysplanreviewcity", "days_plan_review_city", "integer"),
    ("daysoutcorrections", "days_out_corrections", "integer"),
    ("numberreviewcycles", "number_review_cycles", "integer"),
    ("initialreviewcompletedate", "initial_review_complete_date", "date"),
    ("planreviewcompletedate", "plan_review_complete_date", "date"),
    ("daysissuepermitcity", "days_issue_permit_city", "integer"),
    ("readytoissuedate", "ready_to_issue_date", "date"),
    ("zoning", "zoning", "text"),
    ("dwellingunittype", "dwelling_unit_type", "text"),
    ("standardplan", "standard_plan", "yes_no"),
    ("dependentbuilding", "dependent_building", "yes_no"),
    ("parentpermitnum", "parent_permit_num", "text"),
    ("housingcategory", "housing_category", "text"),
    ("development_site", "development_site", "text"),
]
DROPPED = {"location1"}  # repeats latitude and longitude

NO_VALUE = ["", "N/A"]
CITY_TYPOS = {"SEATLLE": "SEATTLE", "SEATTTLE": "SEATTLE"}


class StageError(RuntimeError):
    """The raw data isn't what this step expects, so no staging table was saved."""


@dataclass(frozen=True)
class StagedTable:
    """A finished staging table: where it is and how many permits it holds."""

    path: Path
    rows: int


def latest_snapshot(data_dir: Path) -> Path:
    """Find the newest raw snapshot."""
    folders = sorted((data_dir / "raw").glob("snapshot_date=*"))
    if not folders:
        raise StageError("There is no snapshot to clean yet. Run `extract` first.")
    return folders[-1]


def stage(data_dir: Path, snapshot: Path | None = None) -> StagedTable:
    """Clean one raw snapshot and save it as a Parquet file.

    Args:
        data_dir: The folder that holds all pipeline data, usually ``data``.
        snapshot: The raw snapshot folder to clean. By default, the newest one.

    Raises:
        StageError: If columns changed, a value can't be converted, or a permit went missing.
    """
    snapshot = snapshot or latest_snapshot(data_dir)
    manifest = verify_snapshot(snapshot)
    pages = [snapshot / entry["name"] for entry in manifest["permits"]["files"]]
    # Read everything as text. If pandas guessed the types, a zip code would become a number.
    raw = pd.concat(
        [pd.read_csv(page, dtype=str, keep_default_na=False) for page in pages], ignore_index=True
    )

    table = clean(raw)
    expected = manifest["permits"]["rows"]
    if table.num_rows != expected:
        raise StageError(f"Expected {expected:,} permits but got {table.num_rows:,}.")

    path = data_dir / "staging" / snapshot.name / "permits.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(f".partial-{path.name}")
    pq.write_table(table, partial, compression="zstd")
    partial.replace(path)
    log.info("Staging: %s permits in, %s out: %s", f"{expected:,}", f"{table.num_rows:,}", path)
    return StagedTable(path, table.num_rows)


def clean(raw: pd.DataFrame) -> pa.Table:
    """Rename the columns, convert the types, and add ``record_id`` and ``fingerprint``."""
    _check_columns(set(raw.columns))
    text = raw.apply(lambda column: column.str.strip())
    text = text.mask(text.isin(NO_VALUE))
    text["originalcity"] = text["originalcity"].str.upper().replace(CITY_TYPOS)
    text["originalstate"] = text["originalstate"].str.upper()

    tidy = pd.DataFrame({new: _convert(text[old], kind) for old, new, kind in COLUMNS})
    # A fixed order, so that the same permits always give exactly the same file.
    tidy = tidy.sort_values("permit_num")
    schema = pa.schema([(new, TYPES[kind]) for _, new, kind in COLUMNS])
    table = pa.Table.from_pandas(tidy, schema=schema, preserve_index=False)
    table = table.replace_schema_metadata(None)

    fingerprints = pa.array(_fingerprints(table), pa.string())
    return table.add_column(0, "record_id", table["permit_num"]).append_column(
        "fingerprint", fingerprints
    )


def _check_columns(found: set[str]) -> None:
    expected = {old for old, _, _ in COLUMNS} | DROPPED
    if found != expected:
        raise StageError(
            "The city changed its columns. "
            f"Missing: {sorted(expected - found)}. New: {sorted(found - expected)}."
        )


def _convert(values: pd.Series, kind: str) -> pd.Series:
    """Convert one column of text, or fail. A bad value must never quietly become an empty one."""
    try:
        if kind == "integer":
            return pd.to_numeric(values).astype("Int64")
        if kind == "decimal":
            return pd.to_numeric(values).astype("float64")
        if kind == "date":
            # The city always sends midnight. A real time of day would fail here, not get lost.
            return pd.to_datetime(values, format="%Y-%m-%dT00:00:00.000")
        if kind == "yes_no":
            unknown = set(values.dropna()) - {"0", "1"}
            if unknown:
                raise ValueError(f"expected 0 or 1 but got {sorted(unknown)}")
            return values.map({"0": False, "1": True}).astype("boolean")
    except (TypeError, ValueError) as error:
        raise StageError(f"Column {values.name} should be {kind}: {error}") from error
    return values


def _fingerprints(table: pa.Table) -> list[str]:
    """Give each permit a short code made from its cleaned values.

    If any value changes, the code changes, so two snapshots can be compared quickly.
    """
    columns = [column.to_pylist() for column in table.columns]
    return [
        hashlib.sha256(json.dumps(row, default=str).encode()).hexdigest()
        for row in zip(*columns, strict=True)
    ]
