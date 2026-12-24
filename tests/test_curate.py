"""Merging never repeats or loses a permit, and doing it twice changes nothing."""

from datetime import date
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from shapely.geometry import Point

from permits_etl.cli import main
from permits_etl.curate import CurateError, curate, merge_permits

WEEK_1, WEEK_2, WEEK_3 = date(2026, 12, 7), date(2026, 12, 14), date(2026, 12, 21)
SCHEMA = pa.schema(
    {
        "record_id": pa.string(),
        "status": pa.string(),
        "homes": pa.int64(),
        "fingerprint": pa.string(),
        "neighborhood": pa.string(),
        "neighborhood_group": pa.string(),
        "flag_invalid_zip": pa.bool_(),
    }
)


def permit(record_id: str, status: str = "Issued", **changes: object) -> dict[str, object]:
    """Build one pretend permit. Its fingerprint follows its status, as in the real step 4."""
    return {
        "record_id": record_id,
        "status": status,
        "fingerprint": f"code of {status}",
        "neighborhood": "Ballard",
        "neighborhood_group": "Ballard",
        "flag_invalid_zip": False,
    } | changes


def snapshot(*permits: dict[str, object]) -> gpd.GeoDataFrame:
    """Build one week's list of permits."""
    table = pa.Table.from_pylist(list(permits), schema=SCHEMA).to_pandas(types_mapper=pd.ArrowDtype)
    return gpd.GeoDataFrame(table, geometry=[Point(-122.3, 47.6)] * len(table), crs="EPSG:4326")


def save_snapshot(data_dir: Path, day: date, permits: gpd.GeoDataFrame) -> Path:
    """Save the files that the stage and spatial steps would have made."""
    folder = data_dir / "staging" / f"snapshot_date={day}"
    folder.mkdir(parents=True)
    (folder / "permits.parquet").touch()
    permits.to_parquet(folder / "permits_spatial.parquet", index=False)
    return folder


def counts(merge) -> tuple[int, int, int]:
    return merge.added, merge.updated, merge.deleted


def test_a_changed_permit_is_updated_and_the_other_is_left_alone() -> None:
    first = merge_permits(None, snapshot(permit("A"), permit("B")), WEEK_1)
    second = merge_permits(first.table, snapshot(permit("A", "Completed"), permit("B")), WEEK_2)

    assert counts(first) == (2, 0, 0)
    assert counts(second) == (0, 1, 0)
    assert second.table["status"].tolist() == ["Completed", "Issued"]
    assert second.table["first_seen"].tolist() == [WEEK_1, WEEK_1]
    assert second.table["last_changed"].tolist() == [WEEK_2, WEEK_1]


@pytest.mark.parametrize(
    "change", [{"neighborhood": "Fremont"}, {"neighborhood": None}, {"flag_invalid_zip": True}]
)
def test_a_change_that_the_fingerprint_misses_is_still_an_update(change: dict) -> None:
    first = merge_permits(None, snapshot(permit("A")), WEEK_1)
    second = merge_permits(first.table, snapshot(permit("A", **change)), WEEK_2)
    third = merge_permits(second.table, snapshot(permit("A", **change)), WEEK_3)

    assert counts(second) == (0, 1, 0)
    assert counts(third) == (0, 0, 0)


def test_a_vanished_permit_is_kept_and_marked_once() -> None:
    first = merge_permits(None, snapshot(permit("A"), permit("B")), WEEK_1)
    second = merge_permits(first.table, snapshot(permit("B")), WEEK_2)
    third = merge_permits(second.table, snapshot(permit("B")), WEEK_3)

    assert (counts(second), counts(third)) == ((0, 0, 1), (0, 0, 0))
    assert third.table["record_id"].tolist() == ["A", "B"]
    assert third.table["is_deleted_in_source"].tolist() == [True, False]
    assert third.table["deleted_since"].tolist() == [WEEK_2, pd.NA]


def test_a_permit_that_comes_back_is_no_longer_marked() -> None:
    first = merge_permits(None, snapshot(permit("A"), permit("B")), WEEK_1)
    second = merge_permits(first.table, snapshot(permit("B")), WEEK_2)
    third = merge_permits(second.table, snapshot(permit("A"), permit("B")), WEEK_3)

    assert counts(third) == (0, 1, 0)
    row = third.table.iloc[0]
    assert (row["first_seen"], row["last_changed"]) == (WEEK_1, WEEK_3)
    assert not row["is_deleted_in_source"]
    assert pd.isna(row["deleted_since"])


def test_an_older_snapshot_is_refused() -> None:
    first = merge_permits(None, snapshot(permit("A")), WEEK_2)
    with pytest.raises(CurateError, match="would undo changes"):
        merge_permits(first.table, snapshot(permit("A")), WEEK_1)


def test_a_repeated_permit_in_the_snapshot_is_an_error() -> None:
    with pytest.raises(CurateError, match="same permit twice"):
        merge_permits(None, snapshot(permit("A"), permit("A")), WEEK_1)


def test_different_columns_are_an_error() -> None:
    first = merge_permits(None, snapshot(permit("A")), WEEK_1)
    with pytest.raises(CurateError, match="different columns"):
        merge_permits(first.table, snapshot(permit("A")).drop(columns="homes"), WEEK_2)


def test_a_rerun_changes_nothing_and_every_type_survives(tmp_path: Path) -> None:
    save_snapshot(
        tmp_path, WEEK_1, snapshot(permit("A", homes=2), permit("B"), permit("C", homes=1))
    )
    curate(tmp_path)
    save_snapshot(tmp_path, WEEK_2, snapshot(permit("B", "Completed"), permit("C", homes=1)))
    first = curate(tmp_path)
    first_bytes = first.path.read_bytes()
    second = curate(tmp_path)

    assert counts(first.merge) == (0, 1, 1)
    assert counts(second.merge) == (0, 0, 0)
    assert second.path.read_bytes() == first_bytes
    assert [file.name for file in first.path.parent.iterdir()] == ["permits.parquet"]
    saved = pq.read_table(first.path)
    assert saved["homes"].to_pylist() == [2, None, 1]
    assert saved.schema.field("homes").type == pa.int64()
    assert saved.schema.field("deleted_since").type == pa.date32()
    assert saved.schema.field("is_deleted_in_source").type == pa.bool_()
    assert gpd.read_parquet(first.path).crs == "EPSG:4326"


def test_forgetting_the_spatial_step_explains_what_to_do(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    save_snapshot(tmp_path, WEEK_1, snapshot(permit("A")))
    newest = save_snapshot(tmp_path, WEEK_2, snapshot(permit("A")))
    (newest / "permits_spatial.parquet").unlink()

    assert main(["--data-dir", str(tmp_path), "curate"]) == 1
    assert "Run `spatial` first" in capsys.readouterr().err


def test_a_new_permit_is_added_next_to_the_old_one() -> None:
    first = merge_permits(None, snapshot(permit("A")), WEEK_1)
    second = merge_permits(first.table, snapshot(permit("A"), permit("B")), WEEK_2)

    assert second.added == 1
    assert second.table["record_id"].tolist() == ["A", "B"]
