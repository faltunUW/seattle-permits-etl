"""The database holds the final table, and each SQL check finds the problem it's made for."""

import json
import shutil
from datetime import date
from pathlib import Path

import duckdb
import geopandas as gpd
import pandas as pd
import pyarrow as pa
import pytest
from shapely.geometry import Point

from permits_etl.cli import main
from permits_etl.load import Database, load

TODAY = date(2026, 12, 21)
SCHEMA = pa.schema(
    {
        "record_id": pa.string(),
        "permit_num": pa.string(),
        "status_current": pa.string(),
        "latitude": pa.float64(),
        "longitude": pa.float64(),
        "neighborhood": pa.string(),
        "est_project_cost": pa.float64(),
        "applied_date": pa.date32(),
        "issued_date": pa.date32(),
        "completed_date": pa.date32(),
        "flag_placeholder_date": pa.bool_(),
        "flag_missing_coords": pa.bool_(),
        "is_deleted_in_source": pa.bool_(),
    }
)


def permit(record_id: str, **changes: object) -> dict[str, object]:
    """Build one pretend permit with nothing wrong. It isn't completed yet."""
    return {
        "record_id": record_id,
        "permit_num": record_id,
        "status_current": "Issued",
        "latitude": 47.6,
        "longitude": -122.3,
        "neighborhood": "Ballard",
        "est_project_cost": 1000.0,
        "applied_date": date(2026, 12, 1),
        "issued_date": date(2026, 12, 2),
        "flag_placeholder_date": False,
        "flag_missing_coords": False,
        "is_deleted_in_source": False,
    } | changes


def save(
    data_dir: Path,
    *permits: dict[str, object],
    downloaded: int | None = None,
    city_updated: str = "2026-12-20",
    points: list[Point | None] | None = None,
) -> None:
    """Save the final table and the download's manifest, as the earlier steps would have."""
    table = pa.Table.from_pylist(list(permits), schema=SCHEMA).to_pandas(types_mapper=pd.ArrowDtype)
    points = points or [Point(-122.3, 47.6)] * len(permits)
    (data_dir / "curated").mkdir(exist_ok=True)
    gpd.GeoDataFrame(table, geometry=points, crs="EPSG:4326").to_parquet(
        data_dir / "curated" / "permits.parquet", index=False
    )
    manifest = {
        "snapshot_date": "2026-12-21",
        "permits": {
            "source_updated_at": f"{city_updated}T02:00:00+00:00",
            "rows": len(permits) if downloaded is None else downloaded,
            "files": [],
        },
        "neighborhoods": {"files": []},
    }
    folder = data_dir / "raw" / "snapshot_date=2026-12-21"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


def failed(database: Database) -> list[str]:
    """List the names of the checks that found a problem."""
    return [check.name for check in database.checks if not check.passed]


def test_good_data_passes_every_check(tmp_path: Path) -> None:
    save(tmp_path, permit("A"), permit("B"))
    database = load(tmp_path, TODAY)

    assert failed(database) == []
    assert len(database.checks) == 6
    with duckdb.connect(database.path, read_only=True) as saved:
        assert saved.sql("SELECT record_id FROM permits ORDER BY 1").fetchall() == [("A",), ("B",)]


def test_a_repeated_permit_is_found(tmp_path: Path) -> None:
    save(tmp_path, permit("A"), permit("A"), permit("B"))
    database = load(tmp_path, TODAY)

    assert failed(database) == ["permit_appears_once"]
    assert [check.problems for check in database.checks if not check.passed] == [[("A", 2)]]


@pytest.mark.parametrize("downloaded", [1, 3])
def test_a_lost_or_extra_permit_is_found(tmp_path: Path, downloaded: int) -> None:
    save(tmp_path, permit("A"), permit("B"), downloaded=downloaded)
    assert failed(load(tmp_path, TODAY)) == ["row_count_matches_download"]


def test_a_permit_the_city_removed_is_not_counted(tmp_path: Path) -> None:
    save(tmp_path, permit("A"), permit("B", is_deleted_in_source=True), downloaded=1)
    assert failed(load(tmp_path, TODAY)) == []


@pytest.mark.parametrize(
    "column",
    [
        "permit_num",
        "status_current",
        "latitude",
        "neighborhood",
        "est_project_cost",
        "applied_date",
        "issued_date",
    ],
)
def test_a_column_that_is_suddenly_empty_is_found(tmp_path: Path, column: str) -> None:
    save(tmp_path, permit("A", **{column: None}), permit("B"))
    database = load(tmp_path, TODAY)

    assert failed(database) == ["important_columns_are_filled"]
    problems = [check.problems for check in database.checks if not check.passed]
    assert [row[0] for row in problems[0]] == [column]


@pytest.mark.parametrize("column", ["applied_date", "issued_date", "completed_date"])
@pytest.mark.parametrize("day", [date(1900, 1, 1), date(2026, 12, 22)])
def test_an_impossible_date_is_found(tmp_path: Path, column: str, day: date) -> None:
    save(tmp_path, permit("A", **{column: day}), permit("B"))
    assert failed(load(tmp_path, TODAY)) == ["dates_make_sense"]


def test_problems_that_are_already_marked_do_not_fail(tmp_path: Path) -> None:
    unknown_date = permit("A", applied_date=date(1900, 1, 1), flag_placeholder_date=True)
    # 100 permits in total, so that one empty latitude stays under the 2% limit.
    no_location = permit("B", latitude=None, longitude=None, flag_missing_coords=True)
    others = [permit(f"C{number}") for number in range(98)]
    points = [Point(-122.3, 47.6), None] + [Point(-122.3, 47.6)] * 98
    save(tmp_path, unknown_date, no_location, *others, points=points)

    assert failed(load(tmp_path, TODAY)) == []


@pytest.mark.parametrize("point", [None, Point(-122.4, 47.6), Point(-122.3, 47.7)])
def test_a_missing_or_wrong_map_point_is_found(tmp_path: Path, point: Point | None) -> None:
    save(tmp_path, permit("A"), points=[point])
    assert failed(load(tmp_path, TODAY)) == ["map_points_are_valid"]


def test_loading_again_starts_from_an_empty_database(tmp_path: Path) -> None:
    save(tmp_path, permit("A"), permit("B"))
    load(tmp_path, TODAY)
    save(tmp_path, permit("C"))
    # A run that was cut off can leave an unfinished database behind.
    shutil.copy(tmp_path / "permits.duckdb", tmp_path / ".partial-permits.duckdb")
    database = load(tmp_path, TODAY)

    assert (database.rows, failed(database)) == (1, [])
    assert [file.name for file in tmp_path.glob("*permits.duckdb*")] == ["permits.duckdb"]


def test_a_failed_check_fails_the_command_but_keeps_the_database(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    save(tmp_path, permit("A"), permit("A"))

    assert main(["--data-dir", str(tmp_path), "load"]) == 1
    printed = capsys.readouterr().out
    assert "FAIL  Does every permit appear only once?" in printed
    assert "A | 2" in printed
    assert (tmp_path / "permits.duckdb").exists()


def test_forgetting_the_curate_step_explains_what_to_do(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--data-dir", str(tmp_path), "load"]) == 1
    assert "Run `curate` first" in capsys.readouterr().err


def test_old_data_is_found(tmp_path: Path) -> None:
    save(tmp_path, permit("A"), city_updated="2026-11-21")
    assert failed(load(tmp_path, TODAY)) == ["data_is_up_to_date"]
