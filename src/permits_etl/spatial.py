"""Spatial: put every permit on the map, find its neighborhood, and mark suspicious values.

Every permit is kept, and no value is changed. A problem gets a yes/no column of its own.

Reads one staging table and the neighborhood shapes from the same snapshot, and writes::

    data/staging/snapshot_date=2026-12-22/permits_spatial.parquet
"""

import gzip
import json
import logging
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

from permits_etl.extract import verify_snapshot

log = logging.getLogger(__name__)

LAT_LON = "EPSG:4326"  # how locations are stored
METERS = "EPSG:32610"  # a flat map of the Seattle area, used only to measure distance

# Houseboats and docks are up to about 260 m from the nearest shape, because the shapes stop near
# the shore. The next permit is 445 m away, so 300 m separates the two groups.
OUTSIDE_AFTER_METERS = 300
FIRST_REAL_DATE = date(1901, 1, 1)  # the city writes 1900-01-01 when it doesn't know a date
VERY_HIGH_COST = 1_000_000_000

DATE_COLUMNS = [
    "applied_date",
    "issued_date",
    "expires_date",
    "completed_date",
    "initial_review_complete_date",
    "plan_review_complete_date",
    "ready_to_issue_date",
]
DAYS_COLUMNS = [
    "total_days_plan_review",
    "days_initial_plan_review",
    "days_plan_review_city",
    "days_out_corrections",
    "days_issue_permit_city",
]


class SpatialError(RuntimeError):
    """The input isn't what this step expects, so no spatial table was saved."""


@dataclass(frozen=True)
class SpatialTable:
    """A finished spatial table: where it is, and what was found in it."""

    path: Path
    rows: int
    with_neighborhood: int
    flags: dict[str, int]


def latest_staging(data_dir: Path) -> Path:
    """Find the newest staging table."""
    tables = sorted((data_dir / "staging").glob("snapshot_date=*/permits.parquet"))
    if not tables:
        raise SpatialError("There is no cleaned table yet. Run `stage` first.")
    return tables[-1]


def add_spatial(data_dir: Path) -> SpatialTable:
    """Add points, neighborhoods and flags to the newest staging table, and save the result.

    Args:
        data_dir: The folder that holds all pipeline data, usually ``data``.

    Raises:
        SpatialError: If the shapes can't be used, or a permit was lost or repeated.
    """
    source = latest_staging(data_dir)
    # The pyarrow types keep whole numbers whole, even in a column with empty cells.
    permits = pd.read_parquet(source, dtype_backend="pyarrow")
    shapes = read_neighborhoods(data_dir / "raw" / source.parent.name)

    result = add_flags(add_neighborhoods(add_points(permits), shapes), shapes)
    if result["record_id"].tolist() != permits["record_id"].tolist():
        raise SpatialError("The permits changed while neighborhoods were added.")

    path = source.with_name("permits_spatial.parquet")
    partial = path.with_name(f".partial-{path.name}")
    result.to_parquet(partial, index=False, compression="zstd")
    partial.replace(path)

    flags = {name: int(result[name].sum()) for name in result if name.startswith("flag_")}
    found = int(result["neighborhood"].notna().sum())
    log.info("Spatial: %s permits in, %s out: %s", f"{len(permits):,}", f"{len(result):,}", path)
    return SpatialTable(path, len(result), found, flags)


def read_neighborhoods(snapshot: Path) -> gpd.GeoDataFrame:
    """Read the neighborhood shapes from a raw snapshot, and check that they can be used."""
    verify_snapshot(snapshot)
    content = json.loads(gzip.decompress((snapshot / "neighborhoods.geojson.gz").read_bytes()))
    shapes = gpd.GeoDataFrame.from_features(content["features"], crs=LAT_LON)
    missing = {"S_HOOD", "L_HOOD"} - set(shapes.columns)
    if missing:
        raise SpatialError(f"The neighborhoods have no {sorted(missing)} column.")
    shapes = shapes.rename(columns={"S_HOOD": "neighborhood", "L_HOOD": "neighborhood_group"})
    shapes = shapes[["neighborhood", "neighborhood_group", "geometry"]]
    if shapes["neighborhood"].isna().any() or shapes["neighborhood"].duplicated().any():
        raise SpatialError("Every neighborhood needs a name of its own.")
    if not shapes.is_valid.all():
        raise SpatialError("A neighborhood has a broken outline.")
    return shapes


def add_points(permits: pd.DataFrame) -> gpd.GeoDataFrame:
    """Turn latitude and longitude into a map point. No coordinates means no point."""
    longitude = permits["longitude"].to_numpy(dtype=float, na_value=np.nan)
    latitude = permits["latitude"].to_numpy(dtype=float, na_value=np.nan)
    # Longitude comes first, because map software expects x (left-right) before y (up-down).
    points = gpd.GeoSeries(gpd.points_from_xy(longitude, latitude), index=permits.index)
    points[np.isnan(longitude) | np.isnan(latitude)] = None
    return gpd.GeoDataFrame(permits, geometry=points, crs=LAT_LON)


def add_neighborhoods(permits: gpd.GeoDataFrame, shapes: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Find the neighborhood each point is in. Permits outside every shape get an empty one."""
    points = permits[["geometry"]]
    matches = gpd.sjoin(points, shapes, how="inner", predicate="intersects")
    # A point exactly on a border touches two shapes. Keep one, so no permit is ever repeated.
    matches = matches.sort_values("neighborhood")
    matches = matches[~matches.index.duplicated()]
    names = matches[["neighborhood", "neighborhood_group"]].astype("string[pyarrow]")
    return permits.join(names)


def add_flags(permits: gpd.GeoDataFrame, shapes: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Add one yes/no column per problem. An empty value is never counted as a problem."""
    dates = permits[DATE_COLUMNS]
    days = permits[DAYS_COLUMNS]
    zip_code = permits["original_zip"]
    problems = {
        "flag_placeholder_date": (dates < FIRST_REAL_DATE).any(axis=1),
        "flag_missing_coords": permits.geometry.isna(),
        "flag_outside_seattle_land": _is_outside(permits, shapes),
        "flag_duplicate_id": permits["record_id"].duplicated(keep=False),
        "flag_issued_before_applied": permits["issued_date"] < permits["applied_date"],
        "flag_completed_before_issued": permits["completed_date"] < permits["issued_date"],
        "flag_negative_days": (days < 0).any(axis=1),
        "flag_invalid_zip": zip_code.notna() & ~zip_code.str.fullmatch(r"\d{5}"),
        "flag_very_high_cost": permits["est_project_cost"] > VERY_HIGH_COST,
    }
    return permits.assign(
        **{name: found.fillna(False).astype(bool) for name, found in problems.items()}
    )


def _is_outside(permits: gpd.GeoDataFrame, shapes: gpd.GeoDataFrame) -> pd.Series:
    """Mark points far outside the city's land borders. Just off the shore doesn't count."""
    outside = pd.Series(False, index=permits.index)
    # Only permits without a neighborhood can be outside, so measure only those.
    unmatched = permits.geometry[permits["neighborhood"].isna() & permits.geometry.notna()]
    city = shapes.to_crs(METERS).union_all()
    outside[unmatched.index] = unmatched.to_crs(METERS).distance(city) > OUTSIDE_AFTER_METERS
    return outside
