"""The download is complete, untouched and repeatable, or it fails without leaving a snapshot."""

import gzip
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import requests

from permits_etl.extract import (
    NEIGHBORHOODS_URL,
    PERMITS_INFO_URL,
    ExtractError,
    extract,
    verify_snapshot,
)

MONDAY = datetime(2026, 12, 21, 12, tzinfo=UTC)


class FakeCity:
    """Stands in for the city's website, so tests are fast and work without the internet."""

    def __init__(self) -> None:
        self.permits = ["A-CN", "B-CN", "C-DM", "D-CN", "E-CN"]
        self.reported_count = 5
        self.updated_at = [1_000, 1_000]  # the answers before and after the download
        self.neighborhoods: dict[str, Any] = {"features": [{}, {}]}
        self.requests = 0

    def get(self, url: str, params: dict[str, Any] | None = None, **_: Any) -> requests.Response:
        self.requests += 1
        params = params or {}
        if url == PERMITS_INFO_URL:
            return reply({"rowsUpdatedAt": self.updated_at.pop(0)})
        if url == NEIGHBORHOODS_URL:
            return reply({"count": 2} if "returnCountOnly" in params else self.neighborhoods)
        if url.endswith(".json"):
            return reply([{"n": str(self.reported_count)}])
        assert params["$order"] == ":id"  # without a fixed order, pages can overlap
        page = self.permits[params["$offset"] :][: params["$limit"]]
        return reply("permitnum,description\n" + "".join(f'{p},"two\nlines"\n' for p in page))


def reply(content: Any) -> requests.Response:
    response = requests.Response()
    response.status_code = 200
    response._content = (content if isinstance(content, str) else json.dumps(content)).encode()
    return response


@pytest.fixture
def city() -> FakeCity:
    return FakeCity()


def test_every_page_is_saved_exactly_as_served(city: FakeCity, tmp_path: Path) -> None:
    snapshot = extract(tmp_path, city, MONDAY, page_size=2)

    assert snapshot.folder == tmp_path / "raw" / "snapshot_date=2026-12-21"
    assert snapshot.manifest["permits"]["rows"] == 5
    pages = sorted((snapshot.folder / "permits").iterdir())
    assert [page.name for page in pages] == [f"page-000{n}.csv.gz" for n in (1, 2, 3)]
    last_page = gzip.decompress(pages[-1].read_bytes())
    assert last_page == b'permitnum,description\nE-CN,"two\nlines"\n'


def test_second_run_on_the_same_day_downloads_nothing(city: FakeCity, tmp_path: Path) -> None:
    first = extract(tmp_path, city, MONDAY)
    requests_before = city.requests
    second = extract(tmp_path, city, MONDAY)

    assert (first.is_new, second.is_new) == (True, False)
    assert second.manifest == first.manifest
    assert city.requests == requests_before


def _rows_missing(city: FakeCity) -> None:
    city.reported_count = 6


def _page_empty(city: FakeCity) -> None:
    city.reported_count = 7


def _row_repeated(city: FakeCity) -> None:
    city.permits[4] = "A-CN"


def _updated_during_download(city: FakeCity) -> None:
    city.updated_at = [1_000, 2_000]


def _hidden_map_error(city: FakeCity) -> None:
    city.neighborhoods = {"error": {"code": 400}}


@pytest.mark.parametrize(
    ("problem", "message"),
    [
        (_rows_missing, "expected 6 rows but got 5"),
        (_page_empty, "came back empty"),
        (_row_repeated, "downloaded twice"),
        (_updated_during_download, "mid-download"),
        (_hidden_map_error, "expected 2 shapes but got 0"),
    ],
)
def test_a_bad_download_fails_and_leaves_no_snapshot(
    problem: Any, message: str, city: FakeCity, tmp_path: Path
) -> None:
    problem(city)
    with pytest.raises(ExtractError, match=message):
        extract(tmp_path, city, MONDAY, page_size=2)
    assert not list((tmp_path / "raw").glob("snapshot_date=*"))


def test_a_changed_file_is_noticed(city: FakeCity, tmp_path: Path) -> None:
    folder = extract(tmp_path, city, MONDAY).folder
    (folder / "permits" / "page-0001.csv.gz").write_bytes(gzip.compress(b"edited"))
    with pytest.raises(ExtractError, match="changed after it was downloaded"):
        verify_snapshot(folder)


def test_a_new_day_gets_its_own_folder(city: FakeCity, tmp_path: Path) -> None:
    tuesday = datetime(2026, 12, 22, 12, tzinfo=UTC)

    first = extract(tmp_path, city, MONDAY)
    second = extract(tmp_path, FakeCity(), tuesday)

    assert first.folder != second.folder
    assert first.folder.exists()
