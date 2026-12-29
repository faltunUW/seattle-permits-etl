"""Storage: keep the important files in a private AWS S3 bucket, as well as on this computer.

Only ``run --target s3`` and ``cloud`` use this. The bucket has the same layout as ``data/``::

    raw/snapshot_date=2026-12-22/...   every download, never changed afterwards
    curated/permits.parquet            the final table

GitHub's computers start empty every week, so the bucket is the main copy: a run begins with the
table from the bucket, and puts the new table back at the end.
"""

import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import boto3
import duckdb
from boto3.exceptions import Boto3Error
from botocore.exceptions import BotoCoreError, ClientError

log = logging.getLogger(__name__)

TABLE = "curated/permits.parquet"


class StorageError(RuntimeError):
    """The bucket couldn't be reached, or refused what we asked."""


@dataclass(frozen=True)
class CloudTable:
    """What DuckDB found in the final table in the bucket."""

    permits: int
    newest_change: str


class Bucket:
    """One S3 bucket, and the few things that the pipeline does with it."""

    def __init__(self, name: str, client: Any = None) -> None:
        """Remember which bucket to use.

        Args:
            name: The name of the bucket.
            client: The connection to S3. By default, one that finds your AWS login by itself.
        """
        self.name = name
        with _clear_errors():
            self.client = client or boto3.client("s3")

    def fetch(self, data_dir: Path, snapshot_name: str) -> None:
        """Get what this run needs to start: the final table, and today's snapshot if it's there.

        A file from the bucket replaces the one on this computer. If the bucket has no final table
        yet, the one on this computer stays, and becomes the first one in the bucket.
        """
        if self._has(TABLE):
            self._download(TABLE, data_dir / TABLE)
            log.info("Fetched the final table from the bucket")
        else:
            log.info("The bucket has no final table yet")

        folder = f"raw/{snapshot_name}"
        if self._has(f"{folder}/manifest.json"):
            self._download(f"{folder}/manifest.json", data_dir / folder / "manifest.json")
            for name in _files_in(data_dir / folder):
                self._download(f"{folder}/{name}", data_dir / folder / name)
            log.info("Fetched today's snapshot from the bucket")

    def upload_snapshot(self, folder: Path) -> None:
        """Save a snapshot in the bucket, unless it's already there."""
        manifest = f"raw/{folder.name}/manifest.json"
        if self._has(manifest):
            log.info("The bucket already has this snapshot, so nothing was uploaded")
            return
        for name in _files_in(folder):
            self._upload(folder / name, f"raw/{folder.name}/{name}")
        # The manifest goes last. If it's in the bucket, then so is everything it lists.
        self._upload(folder / "manifest.json", manifest)
        log.info("Uploaded the snapshot to the bucket")

    def upload_table(self, data_dir: Path) -> None:
        """Replace the final table in the bucket with the one on this computer."""
        self._upload(data_dir / TABLE, TABLE)
        log.info("Uploaded the final table to the bucket")

    def query(self) -> CloudTable:
        """Ask DuckDB about the final table, without downloading the whole file."""
        with _clear_errors(), duckdb.connect() as database:
            database.execute("INSTALL httpfs")
            database.execute("LOAD httpfs")
            database.execute(self._duckdb_login())
            permits, newest = database.execute(
                "SELECT count(*), max(last_changed) FROM read_parquet(?)",
                [f"s3://{self.name}/{TABLE}"],
            ).fetchone()
        return CloudTable(permits, str(newest))

    def _duckdb_login(self) -> str:
        """Lend DuckDB the same temporary AWS pass. It's only kept in memory."""
        credentials = boto3.Session().get_credentials()
        if credentials is None:
            raise StorageError("AWS doesn't know who you are. Run `aws login`, then try again.")
        login = credentials.get_frozen_credentials()
        protocol, _, address = self.client.meta.endpoint_url.partition("://")
        options = {
            "KEY_ID": login.access_key,
            "SECRET": login.secret_key,
            "SESSION_TOKEN": login.token,
            "REGION": self.client.meta.region_name,
        }
        if not address.endswith(".amazonaws.com"):
            # The pretend AWS that the tests use has an address of its own.
            options |= {"ENDPOINT": address, "URL_STYLE": "path", "USE_SSL": protocol == "https"}
        listed = "".join(
            f", {key} '{str(value).replace(chr(39), chr(39) * 2)}'"
            for key, value in options.items()
            if value is not None
        )
        return f"CREATE SECRET (TYPE s3{listed})"

    def _has(self, key: str) -> bool:
        with _clear_errors():
            found = self.client.list_objects_v2(Bucket=self.name, Prefix=key, MaxKeys=1)
        return any(entry["Key"] == key for entry in found.get("Contents", []))

    def _download(self, key: str, path: Path) -> None:
        # Download next to the old file, and replace it only when the new one is complete.
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_name(f".partial-{path.name}")
        with _clear_errors():
            self.client.download_file(self.name, key, str(partial))
        partial.replace(path)

    def _upload(self, path: Path, key: str) -> None:
        with _clear_errors():
            self.client.upload_file(str(path), self.name, key)


def _files_in(snapshot: Path) -> list[str]:
    """List the files of a snapshot, according to its manifest."""
    manifest = json.loads((snapshot / "manifest.json").read_text(encoding="utf-8"))
    return [
        entry["name"] for part in ("permits", "neighborhoods") for entry in manifest[part]["files"]
    ]


@contextmanager
def _clear_errors() -> Iterator[None]:
    """Turn the errors of AWS and DuckDB into one that says what to do."""
    try:
        yield
    except (BotoCoreError, ClientError, Boto3Error, duckdb.Error) as error:
        raise StorageError(
            f"AWS S3 didn't do what we asked: {error}\n"
            "Check that you're signed in (`aws login`) and that the bucket name is right."
        ) from error
