"""The command line: turns what you type into a call to the pipeline."""

import argparse
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from permits_etl import __version__
from permits_etl.curate import CurateError, curate
from permits_etl.extract import ExtractError, extract
from permits_etl.load import LoadError, load
from permits_etl.spatial import SpatialError, add_spatial
from permits_etl.stage import StageError, stage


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
    commands.add_parser("run", help="run the whole pipeline")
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
        for check in database.checks:
            print(f"  {'PASS' if check.passed else 'FAIL'}  {check.question}")
            if not check.passed:
                print(f"        {check.name}.sql found {len(check.problems):,}. The first ones:")
                for row in check.problems[:3]:
                    print("        " + " | ".join(str(value) for value in row))
        # A failed check is a failed run, so that a scheduled job stops here.
        return 0 if database.passed else 1

    # Fail loudly until every step exists, so that a scheduled job can never report success
    # without having done the whole job.
    print(
        "permits-etl run: this isn't built yet. Try the other commands in order.",
        file=sys.stderr,
    )
    return 1
