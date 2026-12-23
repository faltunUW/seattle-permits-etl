"""Every permit gets the right neighborhood and marks, and none is lost, repeated or changed."""

import gzip
import hashlib
import json
from datetime import date
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from shapely.geometry import box, mapping

from permits_etl.cli import main
from permits_etl.spatial import add_flags, add_neighborhoods, add_points, add_spatial
from permits_etl.stage import COLUMNS, TYPES

# A pretend city: two square neighborhoods side by side. They share the border at -122.35.
WEST = box(-122.40, 47.60, -122.35, 47.65)
EAST = box(-122.35, 47.60, -122.30, 47.65)
SHAPES = gpd.GeoDataFrame(
    {"neighborhood": ["West", "East"], "neighborhood_group": ["Left", "Right"]},
    geometry=[WEST, EAST],
    crs="EPSG:4326",
)
SCHEMA = pa.schema(
    [("record_id", pa.string())]
    + [(new, TYPES[kind]) for _, new, kind in COLUMNS]
    + [("fingerprint", pa.string())]
)
# An ordinary permit in West, with nothing wrong.
GOOD_PERMIT = {
    "latitude": 47.62,
    "longitude": -122.38,
    "applied_date": date(2024, 1, 10),
    "issued_date": date(2024, 3, 5),
    "completed_date": date(2024, 9, 1),
    "original_zip": "98118",
    "est_project_cost": 30000.0,
    "total_days_plan_review": 40,
}


def staged(*changes: dict[str, object]) -> pa.Table:
    """Build a staging table: one good permit per input, with only the given values changed."""
    rows = [{"record_id": f"P{number}"} | GOOD_PERMIT | c for number, c in enumerate(changes)]
    return pa.Table.from_pylist(rows, schema=SCHEMA)


def process(*changes: dict[str, object]) -> pd.DataFrame:
    """Run the whole step on pretend permits, without any files."""
    permits = staged(*changes).to_pandas(types_mapper=pd.ArrowDtype)
    return add_flags(add_neighborhoods(add_points(permits), SHAPES), SHAPES)


def flags_of(change: dict[str, object]) -> set[str]:
    """List the marks that one permit gets."""
    row = process(change).iloc[0]
    return {name for name in row.index if name.startswith("flag_") and row[name]}


def save_inputs(data_dir: Path, permits: pa.Table) -> Path:
    """Save the files that the extract and stage steps would have made."""
    raw = data_dir / "raw" / "snapshot_date=2026-12-21"
    raw.mkdir(parents=True)
    features = [
        {
            "type": "Feature",
            "properties": {"S_HOOD": row.neighborhood, "L_HOOD": row.neighborhood_group},
            "geometry": mapping(row.geometry),
        }
        for row in SHAPES.itertuples()
    ]
    content = gzip.compress(
        json.dumps({"type": "FeatureCollection", "features": features}).encode()
    )
    (raw / "neighborhoods.geojson.gz").write_bytes(content)
    entry = {"name": "neighborhoods.geojson.gz", "sha256": hashlib.sha256(content).hexdigest()}
    manifest = {"permits": {"files": []}, "neighborhoods": {"files": [entry]}}
    (raw / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    table = data_dir / "staging" / raw.name / "permits.parquet"
    table.parent.mkdir(parents=True)
    pq.write_table(permits, table)
    return table


def test_a_permit_gets_the_neighborhood_it_is_in() -> None:
    result = process({"longitude": -122.38}, {"longitude": -122.32})
    assert result["neighborhood"].tolist() == ["West", "East"]
    assert result["neighborhood_group"].tolist() == ["Left", "Right"]


def test_a_permit_on_the_border_is_not_repeated() -> None:
    result = process({"longitude": -122.35})
    assert result["neighborhood"].tolist() == ["East"]


def test_a_permit_without_coordinates_is_kept_and_marked() -> None:
    result = process({"latitude": None, "longitude": None})
    assert len(result) == 1
    assert result["neighborhood"].isna().all()
    assert result.geometry.isna().all()
    assert flags_of({"latitude": None, "longitude": None}) == {"flag_missing_coords"}


def test_only_a_point_far_from_every_neighborhood_is_outside() -> None:
    # 0.001 degrees of latitude is about 111 meters.
    houseboat, far_away = {"latitude": 47.651}, {"latitude": 47.66}
    assert process(houseboat, far_away)["neighborhood"].isna().all()
    assert flags_of(houseboat) == set()
    assert flags_of(far_away) == {"flag_outside_seattle_land"}


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({}, set()),
        ({"expires_date": date(1900, 1, 1)}, {"flag_placeholder_date"}),
        ({"applied_date": date(1901, 1, 1)}, set()),
        ({"issued_date": date(2024, 1, 9)}, {"flag_issued_before_applied"}),
        ({"issued_date": date(2024, 1, 10)}, set()),
        ({"completed_date": date(2024, 3, 4)}, {"flag_completed_before_issued"}),
        ({"total_days_plan_review": -1}, {"flag_negative_days"}),
        ({"days_plan_review_city": -1}, {"flag_negative_days"}),
        ({"days_plan_review_city": 0}, set()),
        ({"est_project_cost": 1_000_000_001.0}, {"flag_very_high_cost"}),
        ({"est_project_cost": 1_000_000_000.0}, set()),
        (dict.fromkeys(set(GOOD_PERMIT) - {"latitude", "longitude"}), set()),
    ],
)
def test_each_problem_gets_its_own_mark(change: dict[str, object], expected: set[str]) -> None:
    assert flags_of(change) == expected


def test_permits_that_share_an_id_are_all_marked() -> None:
    result = process({"record_id": "A"}, {"record_id": "A"}, {"record_id": "B"})
    assert result["flag_duplicate_id"].tolist() == [True, True, False]


def test_saving_changes_no_original_value_and_a_rerun_gives_the_same_file(tmp_path: Path) -> None:
    permits = staged({"housing_units": 2}, {"latitude": None, "longitude": None}, {})
    save_inputs(tmp_path, permits)

    first = add_spatial(tmp_path)
    first_bytes = first.path.read_bytes()
    second = add_spatial(tmp_path)

    assert (first.rows, first.with_neighborhood) == (3, 2)
    assert first.flags["flag_missing_coords"] == 1
    assert second.path.read_bytes() == first_bytes
    saved = pq.read_table(first.path)
    # Same values and same types: whole numbers stay whole, and dates stay dates.
    assert saved.select(SCHEMA.names).cast(SCHEMA).equals(permits)
    assert saved.schema.field("housing_units").type == pa.int64()
    assert saved.schema.field("applied_date").type == pa.date32()
    assert gpd.read_parquet(first.path).crs == "EPSG:4326"
    assert sorted(file.name for file in first.path.parent.iterdir()) == [
        "permits.parquet",
        "permits_spatial.parquet",
    ]


def test_running_spatial_before_stage_explains_what_to_do(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--data-dir", str(tmp_path), "spatial"]) == 1
    assert "Run `stage` first" in capsys.readouterr().err


def test_a_zip_code_that_is_not_five_digits_is_marked() -> None:
    assert flags_of({"original_zip": "0"}) == {"flag_invalid_zip"}
