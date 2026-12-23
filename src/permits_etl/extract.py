"""Extract: save an exact, dated copy of the source data, and prove that it is complete.

One run creates one folder, which is never changed afterwards::

    data/raw/snapshot_date=2026-12-22/
        permits/page-0001.csv.gz ...
        neighborhoods.geojson.gz
        manifest.json
"""

import csv
import gzip
import hashlib
import io
import json
import logging
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

from permits_etl import __version__

log = logging.getLogger(__name__)

PERMITS_URL = "https://data.seattle.gov/resource/76t5-zqzr"
PERMITS_INFO_URL = "https://data.seattle.gov/api/views/76t5-zqzr.json"
NEIGHBORHOODS_URL = (
    "https://services.arcgis.com/ZOyb2t4B0UYuYNYH/arcgis/rest/services/"
    "nma_nhoods_sub/FeatureServer/0/query"
)
PAGE_SIZE = 50_000
TIMEOUT = (10, 120)  # seconds to connect, seconds to wait for data


class ExtractError(RuntimeError):
    """The download is incomplete or can't be trusted, so no snapshot was saved."""


@dataclass(frozen=True)
class Snapshot:
    """A finished download: where it is, what's in it, and whether this run created it."""

    folder: Path
    manifest: dict[str, Any]
    is_new: bool


def make_session() -> requests.Session:
    """Create a web session that retries when the server is briefly busy or failing."""
    retry = Retry(total=5, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504])
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry))
    return session


def extract(
    data_dir: Path,
    session: requests.Session | None = None,
    now: datetime | None = None,
    page_size: int = PAGE_SIZE,
) -> Snapshot:
    """Download today's snapshot, or return the one that already exists.

    Args:
        data_dir: The folder that holds all pipeline data, usually ``data``.
        session: The web session to use. Tests pass a fake one.
        now: The current time. Tests pass a fixed one.
        page_size: How many permits to ask for at a time.

    Raises:
        ExtractError: If anything is missing, repeated, or changed during the download.
    """
    session = session or make_session()
    now = now or datetime.now(UTC)
    raw_dir = data_dir / "raw"
    folder = raw_dir / f"snapshot_date={now.astimezone(UTC):%Y-%m-%d}"
    if folder.exists():
        log.info("Today's snapshot already exists, so nothing was downloaded: %s", folder)
        return Snapshot(folder, verify_snapshot(folder), is_new=False)

    # Work in a temporary folder and rename it only at the very end. If anything fails, there is
    # never a half-finished snapshot that looks like a real one.
    partial = raw_dir / f".partial-{folder.name}"
    if partial.exists():
        shutil.rmtree(partial)
    (partial / "permits").mkdir(parents=True)

    manifest = {
        "snapshot_date": f"{now.astimezone(UTC):%Y-%m-%d}",
        "started_at": now.astimezone(UTC).isoformat(timespec="seconds"),
        "pipeline_version": __version__,
        "permits": _download_permits(session, partial, page_size),
        "neighborhoods": _download_neighborhoods(session, partial),
    }
    (partial / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    verify_snapshot(partial)
    partial.rename(folder)
    log.info("Saved snapshot: %s", folder)
    return Snapshot(folder, manifest, is_new=True)


def verify_snapshot(folder: Path) -> dict[str, Any]:
    """Check every file against the checksum in the manifest, and return the manifest."""
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    for entry in manifest["permits"]["files"] + manifest["neighborhoods"]["files"]:
        path = folder / entry["name"]
        if not path.exists():
            raise ExtractError(f"A snapshot file is missing: {path}")
        if _sha256(path.read_bytes()) != entry["sha256"]:
            raise ExtractError(f"A snapshot file changed after it was downloaded: {path}")
    return manifest


def _download_permits(session: requests.Session, folder: Path, page_size: int) -> dict[str, Any]:
    updated_at = _permits_updated_at(session)
    expected = int(
        _get(session, f"{PERMITS_URL}.json", {"$select": "count(*) as n"}).json()[0]["n"]
    )
    log.info("Permits: the city reports %s rows", f"{expected:,}")

    files: list[dict[str, Any]] = []
    seen: set[str] = set()
    columns: list[str] = []
    for offset in range(0, expected, page_size):
        # A fixed order matters: without it, rows can repeat or go missing between pages.
        query = {"$limit": page_size, "$offset": offset, "$order": ":id"}
        content = _get(session, f"{PERMITS_URL}.csv", query).content
        rows = list(csv.DictReader(io.StringIO(content.decode("utf-8"), newline="")))
        if not rows:
            raise ExtractError(f"Permits: the page starting at row {offset:,} came back empty.")
        columns = columns or list(rows[0])
        if list(rows[0]) != columns:
            raise ExtractError("Permits: the columns changed between pages.")

        ids = {row["permitnum"] for row in rows}
        if len(ids) != len(rows) or ids & seen:
            raise ExtractError("Permits: the same permit number was downloaded twice.")
        seen |= ids
        files.append(_save(folder, f"permits/page-{len(files) + 1:04}.csv.gz", content, len(rows)))
        log.info("Permits: %s of %s", f"{len(seen):,}", f"{expected:,}")

    if len(seen) != expected:
        raise ExtractError(f"Permits: expected {expected:,} rows but got {len(seen):,}.")
    if _permits_updated_at(session) != updated_at:
        raise ExtractError("Permits: the city updated the data mid-download. Please run it again.")
    return {
        "source": PERMITS_URL,
        "source_updated_at": updated_at,
        "rows": len(seen),
        "columns": columns,
        "files": files,
    }


def _download_neighborhoods(session: requests.Session, folder: Path) -> dict[str, Any]:
    everything = {"where": "1=1"}
    count = _get(session, NEIGHBORHOODS_URL, everything | {"returnCountOnly": "true", "f": "json"})
    expected = count.json().get("count")
    reply = _get(session, NEIGHBORHOODS_URL, everything | {"outFields": "*", "f": "geojson"})
    # This service reports some errors with a normal "200 OK", so check the contents too.
    got = len(reply.json().get("features", []))
    if not expected or got != expected:
        raise ExtractError(f"Neighborhoods: expected {expected} shapes but got {got}.")
    log.info("Neighborhoods: %s of %s", got, expected)
    return {
        "source": NEIGHBORHOODS_URL,
        "rows": got,
        "files": [_save(folder, "neighborhoods.geojson.gz", reply.content, got)],
    }


def _permits_updated_at(session: requests.Session) -> str:
    seconds = _get(session, PERMITS_INFO_URL).json()["rowsUpdatedAt"]
    return datetime.fromtimestamp(seconds, UTC).isoformat()


def _get(
    session: requests.Session, url: str, params: dict[str, Any] | None = None
) -> requests.Response:
    try:
        reply = session.get(url, params=params, timeout=TIMEOUT)
        reply.raise_for_status()
    except requests.RequestException as error:
        raise ExtractError(f"Couldn't download {url}: {error}") from error
    return reply


def _save(folder: Path, name: str, content: bytes, rows: int) -> dict[str, Any]:
    # mtime=0 leaves the clock out of the file, so the same data always gives the same checksum.
    packed = gzip.compress(content, mtime=0)
    (folder / name).write_bytes(packed)
    return {"name": name, "rows": rows, "bytes": len(packed), "sha256": _sha256(packed)}


def _sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()
