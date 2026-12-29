"""The bucket and this computer end up with the same files, and problems never reach the bucket.

These tests use moto, a pretend AWS on this computer. They never touch the real one.
"""

from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

import boto3
import pyarrow.parquet as pq
import pytest
import requests
from moto.server import ThreadedMotoServer
from test_run import WEEK_1, WEEK_2, FakeCity, permit

import permits_etl.cli
from permits_etl.extract import extract
from permits_etl.run import Result, RunError, run
from permits_etl.storage import TABLE, Bucket, StorageError

NAME = "pretend-bucket"
SNAPSHOT = "snapshot_date=2026-12-14"


@pytest.fixture
def bucket(monkeypatch: pytest.MonkeyPatch) -> Iterator[Bucket]:
    server = ThreadedMotoServer(ip_address="127.0.0.1", port=0, verbose=False)
    server.start()
    host, port = server.get_host_and_port()
    # Pretend logins, so that a test can never use a real one by accident.
    for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"):
        monkeypatch.setenv(name, "pretend")
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("AWS_ENDPOINT_URL", f"http://{host}:{port}")
    # The pretend AWS remembers files from earlier tests, so empty it first.
    requests.post(f"http://{host}:{port}/moto-api/reset", timeout=10)
    client = boto3.client("s3")
    client.create_bucket(Bucket=NAME)
    yield Bucket(NAME, client)
    server.stop()


def files_in(bucket: Bucket) -> dict[str, str]:
    """List every file in the bucket, with a code that changes if its contents change."""
    found = bucket.client.list_objects_v2(Bucket=bucket.name).get("Contents", [])
    return {entry["Key"]: entry["ETag"] for entry in found}


def run_week(computer: Path, week: datetime, bucket: Bucket, *permits: dict[str, str]) -> Result:
    return run(computer, FakeCity(week, *permits), week, bucket)


def test_a_new_computer_continues_from_the_table_in_the_bucket(
    tmp_path: Path, bucket: Bucket
) -> None:
    run_week(tmp_path / "monday", WEEK_1, bucket, permit("A"), permit("B"))
    # Like at GitHub: next week's computer is empty. B is gone from the city's list.
    result = run_week(tmp_path / "next", WEEK_2, bucket, permit("A"), permit("C"))

    assert result.is_uploaded
    table = pq.read_table(tmp_path / "next" / TABLE).to_pydict()
    assert table["record_id"] == ["A", "B", "C"]
    assert [str(day) for day in table["first_seen"]] == ["2026-12-14", "2026-12-14", "2026-12-21"]
    assert table["is_deleted_in_source"] == [False, True, False]


def test_the_bucket_has_every_file_of_the_snapshot_and_the_table(
    tmp_path: Path, bucket: Bucket
) -> None:
    run_week(tmp_path, WEEK_1, bucket, permit("A"))

    assert set(files_in(bucket)) == {
        f"raw/{SNAPSHOT}/manifest.json",
        f"raw/{SNAPSHOT}/neighborhoods.geojson.gz",
        f"raw/{SNAPSHOT}/permits/page-0001.csv.gz",
        TABLE,
    }


def test_running_again_from_an_empty_computer_changes_nothing_in_the_bucket(
    tmp_path: Path, bucket: Bucket
) -> None:
    run_week(tmp_path / "first", WEEK_1, bucket, permit("A"))
    before = files_in(bucket)
    # The city already has another permit, but today's snapshot is the one in the bucket.
    run_week(tmp_path / "second", WEEK_1, bucket, permit("A"), permit("B"))

    assert files_in(bucket) == before


def test_a_failed_check_keeps_the_last_good_table_in_the_bucket(
    tmp_path: Path, bucket: Bucket
) -> None:
    run_week(tmp_path, WEEK_1, bucket, permit("A"))
    before = files_in(bucket)[TABLE]
    wrong = permit("A", issueddate="2030-01-01T00:00:00.000")
    result = run_week(tmp_path, WEEK_2, bucket, wrong)

    assert not result.report.passed
    assert not result.is_uploaded
    assert files_in(bucket)[TABLE] == before
    # The download itself is kept, to find out what went wrong.
    assert "raw/snapshot_date=2026-12-21/manifest.json" in files_in(bucket)


def test_a_snapshot_moves_to_another_computer_unchanged(tmp_path: Path, bucket: Bucket) -> None:
    first, second = tmp_path / "first", tmp_path / "second"
    snapshot = extract(first, FakeCity(WEEK_1, permit("A")), WEEK_1)
    bucket.upload_snapshot(snapshot.folder)
    bucket.fetch(second, SNAPSHOT)
    # `extract` checks every file against its checksum, and sees that there's nothing to download.
    again = extract(second, FakeCity(WEEK_1, permit("B")), WEEK_1)

    assert not again.is_new
    assert again.manifest == snapshot.manifest


def test_an_interrupted_upload_is_finished_by_the_next_one(tmp_path: Path, bucket: Bucket) -> None:
    snapshot = extract(tmp_path, FakeCity(WEEK_1, permit("A")), WEEK_1)
    bucket.upload_snapshot(snapshot.folder)
    complete = files_in(bucket)
    # Without its manifest, a snapshot in the bucket doesn't count as complete.
    bucket.client.delete_object(Bucket=NAME, Key=f"raw/{SNAPSHOT}/manifest.json")
    bucket.upload_snapshot(snapshot.folder)

    assert files_in(bucket) == complete


def test_an_empty_bucket_leaves_the_table_on_this_computer_alone(
    tmp_path: Path, bucket: Bucket
) -> None:
    table = tmp_path / TABLE
    table.parent.mkdir(parents=True)
    table.write_bytes(b"my table")
    bucket.fetch(tmp_path, SNAPSHOT)

    assert table.read_bytes() == b"my table"


def test_a_missing_bucket_names_the_step(tmp_path: Path, bucket: Bucket) -> None:
    with pytest.raises(RunError, match=r"Step 1 of 9 \(fetch\) failed: AWS S3 didn't"):
        run_week(tmp_path, WEEK_1, Bucket("no-such-bucket", bucket.client), permit("A"))


def test_duckdb_reads_the_table_inside_the_bucket(
    tmp_path: Path,
    bucket: Bucket,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    run_week(tmp_path, WEEK_1, bucket, permit("A"), permit("B"))
    monkeypatch.setenv("AWS_BUCKET", NAME)

    assert permits_etl.cli.main(["cloud"]) == 0
    assert capsys.readouterr().out == "2 permits in the bucket, last changed 2026-12-14\n"


def test_asking_an_empty_bucket_gives_a_clear_error(bucket: Bucket) -> None:
    with pytest.raises(StorageError, match="AWS S3 didn't do what we asked"):
        bucket.query()
