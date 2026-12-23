"""Cleaning changes how values are written, never what they say, and never loses a permit."""

import gzip
import hashlib
import json
from datetime import date
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq
import pytest

from permits_etl.cli import main
from permits_etl.stage import COLUMNS, DROPPED, StageError, clean, stage

EMPTY_PERMIT = {old: "" for old, _, _ in COLUMNS} | {name: "" for name in DROPPED}


def raw(*permits: dict[str, str]) -> pd.DataFrame:
    """Build raw permits. Each test names only the columns it cares about; the rest are empty."""
    return pd.DataFrame([EMPTY_PERMIT | {"permitnum": "A-CN"} | permit for permit in permits])


def save_snapshot(data_dir: Path, day: str, permits: pd.DataFrame) -> Path:
    """Save permits the way the extract step does."""
    folder = data_dir / "raw" / f"snapshot_date={day}"
    (folder / "permits").mkdir(parents=True)
    content = gzip.compress(permits.to_csv(index=False).encode())
    (folder / "permits" / "page-0001.csv.gz").write_bytes(content)
    page = {"name": "permits/page-0001.csv.gz", "sha256": hashlib.sha256(content).hexdigest()}
    manifest = {"permits": {"rows": len(permits), "files": [page]}, "neighborhoods": {"files": []}}
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return folder


@pytest.mark.parametrize(
    ("old", "text", "new", "value"),
    [
        ("applieddate", "2024-03-05T00:00:00.000", "applied_date", date(2024, 3, 5)),
        ("applieddate", "1900-01-01T00:00:00.000", "applied_date", date(1900, 1, 1)),
        ("applieddate", "", "applied_date", None),
        ("housingunits", "-2.0", "housing_units", -2),
        ("estprojectcost", "30000.5000", "est_project_cost", 30000.5),
        ("dependentbuilding", "1", "dependent_building", True),
        ("standardplan", "", "standard_plan", None),
        ("originalzip", "98118", "original_zip", "98118"),
        ("permitclass", "N/A", "permit_class", None),
        ("originalcity", "Seattle", "original_city", "SEATTLE"),
        ("originalcity", "SEATLLE", "original_city", "SEATTLE"),
        ("originalcity", "TUKWILA", "original_city", "TUKWILA"),
    ],
)
def test_values_get_real_types(old: str, text: str, new: str, value: object) -> None:
    assert clean(raw({old: text}))[new].to_pylist() == [value]


@pytest.mark.parametrize(
    ("column", "bad_value"),
    [
        ("applieddate", "next Tuesday"),
        ("applieddate", "2024-03-05T14:30:00.000"),
        ("housingunits", "1.5"),
        ("estprojectcost", "a lot"),
        ("dependentbuilding", "2"),
    ],
)
def test_a_value_that_cannot_be_converted_is_an_error(column: str, bad_value: str) -> None:
    with pytest.raises(StageError, match=column):
        clean(raw({column: bad_value}))


def test_a_changed_column_name_is_an_error() -> None:
    with pytest.raises(StageError, match=r"Missing: \['zoning'\]\. New: \['zone'\]"):
        clean(raw({}).rename(columns={"zoning": "zone"}))


def test_the_fingerprint_ignores_row_order_and_spelling() -> None:
    before = clean(raw({"permitnum": "A-CN", "originalcity": "Seattle"}, {"permitnum": "B-CN"}))
    after = clean(raw({"permitnum": "B-CN"}, {"permitnum": "A-CN", "originalcity": "SEATTLE"}))
    assert before["record_id"].to_pylist() == ["A-CN", "B-CN"]
    assert before.equals(after)


def test_the_newest_snapshot_is_cleaned_and_a_rerun_gives_the_same_file(tmp_path: Path) -> None:
    save_snapshot(tmp_path, "2026-12-21", raw({}))
    save_snapshot(tmp_path, "2026-12-28", raw({"permitnum": "A-CN"}, {"permitnum": "B-CN"}))

    first = stage(tmp_path)
    first_bytes = first.path.read_bytes()
    second = stage(tmp_path)

    assert first.path == tmp_path / "staging" / "snapshot_date=2026-12-28" / "permits.parquet"
    assert first.rows == second.rows == pq.ParquetFile(first.path).metadata.num_rows == 2
    assert second.path.read_bytes() == first_bytes
    assert [file.name for file in first.path.parent.iterdir()] == ["permits.parquet"]


def test_a_missing_permit_is_an_error_and_saves_nothing(tmp_path: Path) -> None:
    folder = save_snapshot(tmp_path, "2026-12-21", raw({}))
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    manifest["permits"]["rows"] = 2
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(StageError, match="Expected 2 permits but got 1"):
        stage(tmp_path)
    assert not (tmp_path / "staging").exists()


def test_cleaning_before_downloading_explains_what_to_do(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--data-dir", str(tmp_path), "stage"]) == 1
    assert "Run `extract` first" in capsys.readouterr().err


def test_a_new_status_gives_a_new_fingerprint() -> None:
    before = clean(raw({"statuscurrent": "Issued"}))
    after = clean(raw({"statuscurrent": "Completed"}))
    assert before["fingerprint"].to_pylist() != after["fingerprint"].to_pylist()
