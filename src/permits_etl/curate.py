"""Curate: merge the newest snapshot into the one final table, without repeating any permit.

New permits are added, changed ones are updated, and vanished ones are kept and marked.
Running it again with the same snapshot changes nothing. Reads ``permits_spatial.parquet``, and
writes::

    data/curated/permits.parquet
"""

import logging
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pyarrow as pa

from permits_etl.spatial import latest_staging

log = logging.getLogger(__name__)

DATE = pd.ArrowDtype(pa.date32())
# The columns this step adds, and their types. Every date is the date of a snapshot.
HISTORY = {
    "first_seen": DATE,
    "last_changed": DATE,
    "is_deleted_in_source": pd.ArrowDtype(pa.bool_()),
    "deleted_since": DATE,
}


class CurateError(RuntimeError):
    """The merge can't be trusted, so the final table was left as it was."""


@dataclass(frozen=True)
class Merge:
    """A merged table, and what happened to the permits in this run."""

    table: gpd.GeoDataFrame
    added: int
    updated: int
    deleted: int

    @property
    def changed_anything(self) -> bool:
        """Say whether this run made any difference."""
        return bool(self.added or self.updated or self.deleted)


@dataclass(frozen=True)
class CuratedTable:
    """The final table on disk, and the merge that produced it."""

    path: Path
    merge: Merge


def curate(data_dir: Path) -> CuratedTable:
    """Merge the newest snapshot into the final table.

    Args:
        data_dir: The folder that holds all pipeline data, usually ``data``.

    Raises:
        CurateError: If the snapshot isn't ready, is too old, or doesn't fit the final table.
    """
    folder = latest_staging(data_dir).parent
    source = folder / "permits_spatial.parquet"
    if not source.exists():
        raise CurateError(f"{folder.name} has no neighborhoods yet. Run `spatial` first.")
    snapshot_date = date.fromisoformat(folder.name.removeprefix("snapshot_date="))

    path = data_dir / "curated" / "permits.parquet"
    old = _read(path) if path.exists() else None
    merge = merge_permits(old, _read(source), snapshot_date)

    # If nothing changed, leave the file alone.
    if merge.changed_anything:
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_name(f".partial-{path.name}")
        merge.table.to_parquet(partial, index=False, compression="zstd")
        partial.replace(path)
    log.info("Curated: %s permits: %s", f"{len(merge.table):,}", path)
    return CuratedTable(path, merge)


def merge_permits(
    old: gpd.GeoDataFrame | None, new: gpd.GeoDataFrame, snapshot_date: date
) -> Merge:
    """Combine the final table so far with a new snapshot.

    Args:
        old: The final table so far, or ``None`` the first time.
        new: Every permit in the new snapshot.
        snapshot_date: The date of the new snapshot.
    """
    if old is None:
        # The first time, start from a table with the right columns and no permits.
        old = _with_history(new.iloc[:0])
    _check(old, new, snapshot_date)
    old = old.set_index("record_id", drop=False).rename_axis(None)
    new = _with_history(new).set_index("record_id", drop=False).rename_axis(None)

    is_known = new.index.isin(old.index)
    known, added = new.index[is_known], new.index[~is_known]
    vanished = old.index[~old.index.isin(new.index)]

    before, after = old.loc[known], new.loc[known]
    came_back = before["is_deleted_in_source"].astype(bool)
    updated = known[_is_different(before, after) | came_back]

    # Take every value from the new snapshot, and only the history from the old table.
    new["is_deleted_in_source"] = False
    new.loc[known, "first_seen"] = before["first_seen"]
    new.loc[known, "last_changed"] = before["last_changed"]
    new.loc[added, "first_seen"] = snapshot_date
    new.loc[added.append(updated), "last_changed"] = snapshot_date

    # Keep vanished permits as they were, and mark the ones that vanished just now.
    kept = old.loc[vanished].copy()
    deleted = vanished[~kept["is_deleted_in_source"].astype(bool)]
    kept.loc[deleted, "is_deleted_in_source"] = True
    kept.loc[deleted, ["last_changed", "deleted_since"]] = snapshot_date

    table = pd.concat([new, kept]) if len(kept) else new
    table = table.astype(HISTORY).sort_index().reset_index(drop=True)
    if len(table) != len(old) + len(added) or table["record_id"].duplicated().any():
        raise CurateError("A permit was lost or repeated during the merge.")
    return Merge(table, len(added), len(updated), len(deleted))


def _read(path: Path) -> gpd.GeoDataFrame:
    # The pyarrow types keep whole numbers whole, even in a column with empty cells.
    return gpd.read_parquet(path, to_pandas_kwargs={"types_mapper": pd.ArrowDtype})


def _with_history(permits: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    empty = {name: pd.Series(pd.NA, permits.index, kind) for name, kind in HISTORY.items()}
    return permits.assign(**empty)


def _check(old: gpd.GeoDataFrame, new: gpd.GeoDataFrame, snapshot_date: date) -> None:
    if new["record_id"].duplicated().any():
        raise CurateError("The snapshot lists the same permit twice.")
    if list(old.columns) != [*new.columns, *HISTORY]:
        raise CurateError("The snapshot and the final table have different columns.")
    newest = old["last_changed"].max()
    if pd.notna(newest) and snapshot_date < newest:
        raise CurateError(
            f"The final table already has data from {newest}. "
            f"Merging the older snapshot from {snapshot_date} would undo changes."
        )


def _is_different(before: pd.DataFrame, after: pd.DataFrame) -> pd.Series:
    """Compare two versions of the same permits: is anything different?"""
    # The fingerprint covers everything from the city. The neighborhood and flags are our own
    # additions, made after the fingerprint, so they're compared separately.
    flags = [name for name in after if name.startswith("flag_")]
    columns = ["fingerprint", "neighborhood", "neighborhood_group", *flags]
    before, after = before[columns], after[columns]
    # Comparing with an empty value gives no answer, so check separately whether one is empty.
    different = (before != after).fillna(False).astype(bool)
    return (different | (before.isna() != after.isna())).any(axis=1)
