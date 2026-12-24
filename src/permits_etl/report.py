"""Report: show in one page whether the data can be trusted, and draw the map.

All numbers come from the finished database and files, not from the steps that made them.
Reads ``data/permits.duckdb``, and writes::

    data/report/quality_report.md
    data/report/permits_map.png
"""

import logging
from dataclasses import dataclass
from datetime import date
from itertools import pairwise
from pathlib import Path

import duckdb
import geopandas as gpd
import pyarrow.parquet as pq
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.figure import Figure
from matplotlib.patches import Patch

from permits_etl.load import Check, Database
from permits_etl.spatial import METERS, read_neighborhoods

log = logging.getLogger(__name__)

METERS_PER_MILE = 1609.344
# Permits per square mile. These never change, so that maps from different weeks can be compared.
MAP_LIMITS = [0, 1000, 2000, 3000, 4000, 6000]
MAP_COLORS = ["#ffffcc", "#c7e9b4", "#7fcdbb", "#41b6c4", "#2c7fb8", "#253494"]
DATA_DICTIONARY = (
    "https://github.com/faltunUW/seattle-permits-etl/blob/main/docs/DATA_DICTIONARY.md"
)


@dataclass(frozen=True)
class RowCounts:
    """How many permits there were after each step."""

    downloaded: int
    cleaned: int
    with_map_points: int
    final_table: int
    still_listed: int
    removed_by_city: int
    database: int

    @property
    def match(self) -> bool:
        """Say whether every permit is accounted for."""
        same_snapshot = {self.downloaded, self.cleaned, self.with_map_points, self.still_listed}
        same_table = {self.final_table, self.still_listed + self.removed_by_city, self.database}
        return len(same_snapshot) == 1 and len(same_table) == 1


@dataclass(frozen=True)
class Report:
    """The finished report, and whether the data passed."""

    path: Path
    map_path: Path
    rows: RowCounts
    passed: bool


def write_report(data_dir: Path, loaded: Database) -> Report:
    """Write the quality report and draw the map.

    Args:
        data_dir: The folder that holds all pipeline data, usually ``data``.
        loaded: The finished database and the results of its checks.
    """
    folder = data_dir / "report"
    folder.mkdir(parents=True, exist_ok=True)
    path, map_path = folder / "quality_report.md", folder / "permits_map.png"

    with duckdb.connect(loaded.path, read_only=True) as database:
        database.execute("LOAD spatial")
        snapshot_date = database.execute("SELECT snapshot_date FROM snapshot").fetchone()[0]
        rows = count_rows(data_dir, database, snapshot_date)
        shapes = read_neighborhoods(data_dir / "raw" / f"snapshot_date={snapshot_date}")
        draw_map(add_density(shapes, _permits_by_neighborhood(database)), snapshot_date, map_path)
        passed = loaded.passed and rows.match
        text = _build_text(database, loaded.checks, rows, passed)

    path.write_text(text, encoding="utf-8", newline="\n")
    log.info("Report: %s", path)
    return Report(path, map_path, rows, passed)


def count_rows(
    data_dir: Path, database: duckdb.DuckDBPyConnection, snapshot_date: date
) -> RowCounts:
    """Count the permits after each step, from the files themselves."""
    staging = data_dir / "staging" / f"snapshot_date={snapshot_date}"
    downloaded = database.execute("SELECT permits_downloaded FROM snapshot").fetchone()[0]
    total, removed = database.execute(
        "SELECT count(*), count(*) FILTER (WHERE is_deleted_in_source) FROM permits"
    ).fetchone()
    return RowCounts(
        downloaded=downloaded,
        cleaned=_rows_in(staging / "permits.parquet"),
        with_map_points=_rows_in(staging / "permits_spatial.parquet"),
        final_table=_rows_in(data_dir / "curated" / "permits.parquet"),
        still_listed=total - removed,
        removed_by_city=removed,
        database=total,
    )


def add_density(shapes: gpd.GeoDataFrame, permits: dict[str, int]) -> gpd.GeoDataFrame:
    """Add the number of permits, and permits per square mile, to every neighborhood."""
    # Use a flat map in meters: an area in degrees has no meaning.
    shapes = shapes.to_crs(METERS)
    square_miles = shapes.area / METERS_PER_MILE**2
    count = shapes["neighborhood"].map(permits).fillna(0).astype(int)
    return shapes.assign(permits=count, per_square_mile=count / square_miles)


def draw_map(shapes: gpd.GeoDataFrame, snapshot_date: date, path: Path) -> None:
    """Draw the neighborhoods, darker where there are more permits per square mile."""
    figure = Figure(figsize=(8, 9.5), layout="constrained")
    axes = figure.subplots()
    colors = ListedColormap(MAP_COLORS)
    # The last group has no upper limit, so anything above 6,000 gets the darkest color.
    groups = BoundaryNorm([*MAP_LIMITS, float("inf")], colors.N)
    shapes.plot(
        ax=axes,
        color=colors(groups(shapes["per_square_mile"].to_numpy())),
        edgecolor="#666666",
        linewidth=0.4,
    )
    names = [f"{low:,} to {high:,}" for low, high in pairwise(MAP_LIMITS)]
    names[0] = f"under {MAP_LIMITS[1]:,}"
    names.append(f"{MAP_LIMITS[-1]:,} or more")
    figure.legend(
        handles=[
            Patch(facecolor=color, edgecolor="#666666", label=name)
            for color, name in zip(MAP_COLORS, names, strict=True)
        ],
        title="Permits per square mile",
        loc="outside left upper",
        frameon=False,
    )
    axes.set_title("Seattle building permits by neighborhood", fontsize=15, fontweight="bold")
    _draw_scale_bar(axes, shapes)
    figure.supxlabel(
        f"Data: City of Seattle, downloaded {snapshot_date}. Map: UTM zone 10N, north is up.",
        fontsize=8,
        color="#555555",
    )
    axes.set_axis_off()
    figure.savefig(path, dpi=150)


def _draw_scale_bar(axes, shapes: gpd.GeoDataFrame) -> None:
    _, bottom, right, _ = shapes.total_bounds
    bottom -= 800  # meters below the city, so that the bar covers nothing
    left = right - 2 * METERS_PER_MILE
    axes.plot([left, right], [bottom, bottom], color="#333333", linewidth=2)
    axes.annotate(
        "2 miles",
        ((left + right) / 2, bottom),
        xytext=(0, 4),
        textcoords="offset points",
        ha="center",
        fontsize=9,
    )


def _rows_in(path: Path) -> int:
    return pq.read_metadata(path).num_rows


def _permits_by_neighborhood(database: duckdb.DuckDBPyConnection) -> dict[str, int]:
    return dict(
        database.execute(
            """
            SELECT neighborhood, count(*)
            FROM permits
            WHERE neighborhood IS NOT NULL AND NOT is_deleted_in_source
            GROUP BY neighborhood
            ORDER BY count(*) DESC, neighborhood
            """
        ).fetchall()
    )


def _count_changes(database: duckdb.DuckDBPyConnection) -> tuple[int, int, int]:
    """Count what the newest snapshot changed. Running again gives the same answer."""
    return database.execute(
        """
        SELECT
            count(*) FILTER (WHERE first_seen = snapshot_date),
            count(*) FILTER (
                WHERE last_changed = snapshot_date
                AND first_seen < snapshot_date
                AND NOT is_deleted_in_source
            ),
            count(*) FILTER (WHERE deleted_since = snapshot_date)
        FROM permits, snapshot
        """
    ).fetchone()


def _count_flags(database: duckdb.DuckDBPyConnection) -> dict[str, int]:
    columns = [row[0] for row in database.execute("DESCRIBE permits").fetchall()]
    flags = [name for name in columns if name.startswith("flag_")]
    counts = ", ".join(f"count(*) FILTER (WHERE {name})" for name in flags)
    found = database.execute(f"SELECT {counts} FROM permits WHERE NOT is_deleted_in_source")
    return dict(zip(flags, found.fetchone(), strict=True))


def _build_text(
    database: duckdb.DuckDBPyConnection, checks: list[Check], rows: RowCounts, passed: bool
) -> str:
    snapshot_date, city_updated, checked_on = database.execute(
        "SELECT snapshot_date, city_updated_on, checked_on FROM snapshot"
    ).fetchone()
    added, updated, removed = _count_changes(database)
    busiest = list(_permits_by_neighborhood(database).items())[:10]
    failed = [check for check in checks if not check.passed]

    parts = [
        "# Quality report: Seattle building permits",
        "**Result: every check passed.**"
        if passed
        else "**Result: PROBLEMS FOUND. Don't use this data before reading the report.**",
        f"Downloaded {snapshot_date} · last updated by the city {city_updated} · "
        f"checked {checked_on} (all UTC)",
        "## Where every permit went",
        _table(
            ["After this step", "Permits"],
            [
                ["Downloaded from the city", rows.downloaded],
                ["Cleaned", rows.cleaned],
                ["Map points and flags added", rows.with_map_points],
                ["Final table", rows.final_table],
                ["· still on the city's list", rows.still_listed],
                ["· removed by the city, kept and marked", rows.removed_by_city],
                ["Database", rows.database],
            ],
        ),
        "Every permit is accounted for."
        if rows.match
        else "**The numbers don't match: a permit was lost or repeated.**",
        "## What this snapshot changed",
        _table(["Change", "Permits"], [["New", added], ["Updated", updated], ["Removed", removed]]),
        "## Checks",
        _table(
            ["Result", "Question"],
            [["PASS" if check.passed else "**FAIL**", check.question] for check in checks],
        ),
    ]
    for check in failed:
        examples = "\n".join(" | ".join(map(str, row)) for row in check.problems[:10])
        parts += [
            f"### `{check.name}` found {len(check.problems):,}",
            f"The first ones:\n\n```text\n{examples}\n```",
        ]
    parts += [
        "## Known problems in the city's data",
        "These permits are kept and marked, so everyone can decide whether to use them. "
        f"The [data dictionary]({DATA_DICTIONARY}) explains each mark.",
        _table(["Mark", "Permits"], [[f"`{k}`", n] for k, n in _count_flags(database).items()]),
        "## Map",
        "![Seattle building permits per square mile, by neighborhood](permits_map.png)",
        "The map shows permits per square mile, because a large neighborhood has more permits "
        "just by being large. These have the most permits in total:",
        _table(["Neighborhood", "Permits"], [list(row) for row in busiest]),
    ]
    return "\n\n".join(parts) + "\n"


def _table(header: list[str], rows: list[list[str | int]]) -> str:
    """Write a Markdown table. Numbers get thousands separators."""
    lines = [header, ["---"] * len(header)]
    lines += [[f"{cell:,}" if isinstance(cell, int) else cell for cell in row] for row in rows]
    return "\n".join(f"| {' | '.join(line)} |" for line in lines)
