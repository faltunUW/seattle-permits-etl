"""One command does the whole job, says which step failed, and reports what it found."""

import csv
import io
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import geopandas as gpd
import pyarrow.parquet as pq
import pytest
import requests
from shapely.geometry import box, mapping

import permits_etl.cli
from permits_etl.extract import NEIGHBORHOODS_URL, PERMITS_INFO_URL
from permits_etl.report import RowCounts, add_density, write_report
from permits_etl.run import Result, RunError, run
from permits_etl.stage import COLUMNS, DROPPED

WEEK_1 = datetime(2026, 12, 14, 12, tzinfo=UTC)
WEEK_2 = WEEK_1 + timedelta(days=7)
# A pretend city: two square neighborhoods side by side.
SHAPES = {
    "West": box(-122.40, 47.60, -122.35, 47.65),
    "East": box(-122.35, 47.60, -122.30, 47.65),
}


def permit(number: str, **changes: str) -> dict[str, str]:
    """Build one pretend permit as the city sends it, where everything is text."""
    empty = {name: "" for name, _, _ in COLUMNS} | {name: "" for name in DROPPED}
    return (
        empty
        | {
            "permitnum": number,
            "statuscurrent": "Issued",
            "latitude": "47.62",
            "longitude": "-122.38",
            "estprojectcost": "1000",
            "applieddate": "2026-01-10T00:00:00.000",
            "issueddate": "2026-02-10T00:00:00.000",
        }
        | changes
    )


class FakeCity:
    """Stands in for the city's website, so tests are fast and work without the internet."""

    def __init__(self, now: datetime, *permits: dict[str, str]) -> None:
        self.updated_at = int((now - timedelta(days=1)).timestamp())
        self.permits = permits
        self.is_online = True

    def get(self, url: str, params: dict[str, Any] | None = None, **_: Any) -> requests.Response:
        if not self.is_online:
            raise requests.ConnectionError("no internet")
        if url == PERMITS_INFO_URL:
            return reply({"rowsUpdatedAt": self.updated_at})
        if url == NEIGHBORHOODS_URL:
            return reply({"count": 2, "type": "FeatureCollection", "features": features()})
        if url.endswith(".json"):
            return reply([{"n": str(len(self.permits))}])
        page = io.StringIO()
        writer = csv.DictWriter(page, list(self.permits[0]))
        writer.writeheader()
        writer.writerows(self.permits)
        return reply(page.getvalue())


def features() -> list[dict[str, Any]]:
    return [
        {
            "type": "Feature",
            "properties": {"S_HOOD": name, "L_HOOD": "City"},
            "geometry": mapping(shape),
        }
        for name, shape in SHAPES.items()
    ]


def reply(content: Any) -> requests.Response:
    response = requests.Response()
    response.status_code = 200
    response._content = (content if isinstance(content, str) else json.dumps(content)).encode()
    return response


def run_week(data_dir: Path, week: datetime, *permits: dict[str, str]) -> Result:
    return run(data_dir, FakeCity(week, *permits), week)


def test_two_weekly_runs_end_in_one_correct_report(tmp_path: Path) -> None:
    run_week(tmp_path, WEEK_1, permit("A"), permit("B"), permit("C"))
    # In week 2, A is completed, B is the same, C is gone, and D and E are new.
    result = run_week(
        tmp_path,
        WEEK_2,
        permit("A", statuscurrent="Completed"),
        permit("B"),
        permit("D", longitude="-122.32"),
        permit("E", originalzip="0"),
    )

    assert result.report.passed
    assert result.report.rows == RowCounts(4, 4, 4, 5, 4, 1, 5)
    text = result.report.path.read_text(encoding="utf-8")
    assert "**Result: every check passed.**" in text
    assert "| New | 2 |\n| Updated | 1 |\n| Removed | 1 |" in text
    assert "| `flag_invalid_zip` | 1 |" in text
    assert "| West | 3 |\n| East | 1 |" in text
    assert result.report.map_path.read_bytes().startswith(b"\x89PNG")


def test_running_again_on_the_same_day_changes_nothing(tmp_path: Path) -> None:
    first = run_week(tmp_path, WEEK_1, permit("A"), permit("B"))
    files = [tmp_path / "curated" / "permits.parquet", first.report.path, first.report.map_path]
    before = [file.read_bytes() for file in files]
    run_week(tmp_path, WEEK_1, permit("A"), permit("B"))

    assert [file.read_bytes() for file in files] == before


def test_a_failed_step_stops_the_run_and_keeps_last_weeks_table(tmp_path: Path) -> None:
    run_week(tmp_path, WEEK_1, permit("A"))
    table = tmp_path / "curated" / "permits.parquet"
    before = table.read_bytes()

    with pytest.raises(RunError) as failure:
        run_week(tmp_path, WEEK_2, permit("A", applieddate="soon"), permit("B"))

    message = str(failure.value)
    assert message.startswith("Step 2 of 6 (stage) failed: ")
    assert "applieddate" in message or "applied_date" in message
    assert "Not run: spatial, curate, load, report." in message
    assert table.read_bytes() == before


def test_an_unexpected_error_also_names_its_step(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def out_of_space(_: Path) -> None:
        raise OSError("the disk is full")

    monkeypatch.setattr("permits_etl.run.curate", out_of_space)
    with pytest.raises(RunError, match=r"Step 4 of 6 \(curate\) failed: the disk is full"):
        run_week(tmp_path, WEEK_1, permit("A"))


def test_a_failed_check_still_gives_a_report(tmp_path: Path) -> None:
    result = run_week(tmp_path, WEEK_1, permit("A", issueddate="2030-01-01T00:00:00.000"))

    assert not result.report.passed
    text = result.report.path.read_text(encoding="utf-8")
    assert "PROBLEMS FOUND" in text
    assert "### `dates_make_sense` found 1" in text
    assert "A | 2026-01-10 | 2030-01-01" in text
    assert result.report.map_path.exists()


@pytest.mark.parametrize(
    ("counts", "match"),
    [
        ((4, 4, 4, 5, 4, 1, 5), True),
        ((4, 3, 4, 5, 4, 1, 5), False),  # lost while cleaning
        ((4, 4, 3, 5, 4, 1, 5), False),  # lost while adding map points
        ((4, 4, 4, 6, 4, 1, 5), False),  # the database and the file differ
        ((5, 4, 4, 5, 4, 1, 5), False),  # the city sent more
    ],
)
def test_a_permit_lost_in_any_step_is_noticed(counts: tuple[int, ...], match: bool) -> None:
    assert RowCounts(*counts).match is match


def test_a_lost_permit_fails_the_report_even_if_every_check_passed(tmp_path: Path) -> None:
    result = run_week(tmp_path, WEEK_1, permit("A"), permit("B"))
    cleaned = tmp_path / "staging" / "snapshot_date=2026-12-14" / "permits.parquet"
    pq.write_table(pq.read_table(cleaned).slice(0, 1), cleaned)
    report = write_report(tmp_path, result.database)

    assert result.database.passed
    assert not report.passed
    assert "a permit was lost or repeated" in report.path.read_text(encoding="utf-8")


def test_a_removed_permit_is_reported_as_a_change_only_once(tmp_path: Path) -> None:
    run_week(tmp_path, WEEK_1, permit("A"), permit("B"))
    run_week(tmp_path, WEEK_2, permit("A"))
    result = run_week(tmp_path, WEEK_2 + timedelta(days=7), permit("A"))

    text = result.report.path.read_text(encoding="utf-8")
    assert "| Removed | 0 |" in text
    assert "| · removed by the city, kept and marked | 1 |" in text


def test_the_map_shows_permits_per_square_mile() -> None:
    # Draw the shapes in meters, then store them as latitude and longitude like the real ones.
    mile, x, y = 1609.344, 550_000, 5_270_000
    shapes = gpd.GeoDataFrame(
        {"neighborhood": ["Small", "Large", "Quiet"]},
        geometry=[
            box(x, y, x + mile, y + mile),
            box(x, y, x + 2 * mile, y + mile),
            box(x, y, x + mile, y + mile),
        ],
        crs="EPSG:32610",
    ).to_crs("EPSG:4326")
    result = add_density(shapes, {"Small": 100, "Large": 100})

    assert result["permits"].tolist() == [100, 100, 0]
    assert result["per_square_mile"].tolist() == pytest.approx([100, 50, 0], rel=0.001)


@pytest.mark.parametrize(("issued", "exit_code"), [("2026-02-10", 0), ("2030-01-01", 1)])
def test_the_command_reports_the_result(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    issued: str,
    exit_code: int,
) -> None:
    city = FakeCity(WEEK_1, permit("A", issueddate=f"{issued}T00:00:00.000"))
    monkeypatch.setattr(permits_etl.cli, "run", lambda data_dir, **_: run(data_dir, city, WEEK_1))

    assert permits_etl.cli.main(["--data-dir", str(tmp_path), "run"]) == exit_code
    printed = capsys.readouterr().out
    assert ("Every check passed." in printed) == (exit_code == 0)
    assert ("PROBLEMS FOUND." in printed) == (exit_code == 1)


def test_no_internet_names_the_download_step(tmp_path: Path) -> None:
    city = FakeCity(WEEK_1, permit("A"))
    city.is_online = False

    with pytest.raises(RunError) as failure:
        run(tmp_path, city, WEEK_1)
    assert str(failure.value).startswith("Step 1 of 6 (extract) failed")
