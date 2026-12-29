"""The command line: turns what you type into a call to the pipeline."""

import argparse
import logging
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from permits_etl import __version__
from permits_etl.curate import CurateError, curate
from permits_etl.extract import ExtractError, extract
from permits_etl.load import Check, LoadError, load
from permits_etl.run import RunError, run
from permits_etl.spatial import SpatialError, add_spatial
from permits_etl.stage import StageError, stage
from permits_etl.storage import Bucket, StorageError


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands and options the program accepts."""
    parser = argparse.ArgumentParser(
        prog="permits-etl",
        description="Turn Seattle's building permits into clean, checked, map-ready tables.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--data-dir", type=Path, default=Path("data"), help="where to keep data (default: data)"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("extract", help="download today's snapshot of the source data")
    commands.add_parser("stage", help="clean the newest snapshot: names, dates and numbers")
    commands.add_parser("spatial", help="add map points, neighborhoods and problem flags")
    commands.add_parser("curate", help="merge the newest snapshot into the final table")
    commands.add_parser("load", help="put the final table in a database and check it with SQL")
    everything = commands.add_parser(
        "run", help="do all of the above in order, then write the report and map"
    )
    everything.add_argument(
        "--target",
        choices=["local", "s3"],
        default="local",
        help="local: keep the files on this computer; s3: also keep them in AWS (default: local)",
    )
    commands.add_parser("cloud", help="ask the final table in AWS how many permits it has")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line and return an exit code: 0 means success, anything else means failure.

    Args:
        argv: The words typed after the program name. ``None`` means "read them from the terminal";
            tests pass a list instead.
    """
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")

    if args.command == "extract":
        try:
            snapshot = extract(args.data_dir)
        except ExtractError as error:
            print(f"Download failed: {error}", file=sys.stderr)
            return 1
        permits, areas = snapshot.manifest["permits"], snapshot.manifest["neighborhoods"]
        print(f"{permits['rows']:,} permits and {areas['rows']} neighborhoods in {snapshot.folder}")
        return 0

    if args.command == "stage":
        try:
            staged = stage(args.data_dir)
        except (ExtractError, StageError) as error:
            print(f"Cleaning failed: {error}", file=sys.stderr)
            return 1
        print(f"{staged.rows:,} permits cleaned in {staged.path}")
        return 0

    if args.command == "spatial":
        try:
            table = add_spatial(args.data_dir)
        except (ExtractError, SpatialError) as error:
            print(f"Adding neighborhoods failed: {error}", file=sys.stderr)
            return 1
        print(f"{table.rows:,} permits, {table.with_neighborhood:,} with a neighborhood")
        for name, count in table.flags.items():
            print(f"  {name:<30}{count:>7,}")
        print(f"Saved in {table.path}")
        return 0

    if args.command == "curate":
        try:
            curated = curate(args.data_dir)
        except (SpatialError, CurateError) as error:
            print(f"Merging failed: {error}", file=sys.stderr)
            return 1
        merge = curated.merge
        print(f"{merge.added:,} added, {merge.updated:,} updated, {merge.deleted:,} deleted")
        print(f"{len(merge.table):,} permits in {curated.path}")
        return 0

    if args.command == "load":
        try:
            database = load(args.data_dir)
        except (ExtractError, StageError, LoadError) as error:
            print(f"Loading failed: {error}", file=sys.stderr)
            return 1
        print(f"{database.rows:,} permits in {database.path}")
        _print_checks(database.checks)
        # A failed check is a failed run, so that a scheduled job stops here.
        return 0 if database.passed else 1

    if args.command == "cloud":
        try:
            table = _bucket().query()
        except StorageError as error:
            print(f"Reading from AWS failed: {error}", file=sys.stderr)
            return 1
        print(f"{table.permits:,} permits in the bucket, last changed {table.newest_change}")
        return 0

    # The only command left is `run`.
    try:
        bucket = _bucket() if args.target == "s3" else None
        result = run(args.data_dir, bucket=bucket)
    except (RunError, StorageError) as error:
        print(error, file=sys.stderr)
        return 1
    _print_checks(result.database.checks)
    report = result.report
    if not report.rows.match:
        print("  FAIL  The number of permits isn't the same after every step")
    print("Every check passed." if report.passed else "PROBLEMS FOUND.", f"Report: {report.path}")
    if bucket and result.is_uploaded:
        print("Saved in the bucket.")
    elif bucket:
        print("The table in the bucket wasn't changed, because of these problems.")
    return 0 if report.passed else 1


def _bucket() -> Bucket:
    """Find the bucket. Its name comes from outside, so that it's never in the code."""
    name = os.environ.get("AWS_BUCKET", "").strip()
    if not name:
        raise StorageError("Which bucket? Put its name in the environment variable AWS_BUCKET.")
    return Bucket(name)


def _print_checks(checks: list[Check]) -> None:
    for check in checks:
        print(f"  {'PASS' if check.passed else 'FAIL'}  {check.question}")
        if not check.passed:
            print(f"        {check.name}.sql found {len(check.problems):,}. The first ones:")
            for row in check.problems[:3]:
                print("        " + " | ".join(str(value) for value in row))
