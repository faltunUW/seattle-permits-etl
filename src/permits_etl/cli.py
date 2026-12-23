"""The command line: turns what you type into a call to the pipeline."""

import argparse
import sys
from collections.abc import Sequence

from permits_etl import __version__


def build_parser() -> argparse.ArgumentParser:
    """Describe the commands and options the program accepts."""
    parser = argparse.ArgumentParser(
        prog="permits-etl",
        description="Turn Seattle's building permits into clean, checked, map-ready tables.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("run", help="run the whole pipeline")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line and return an exit code: 0 means success, anything else means failure.

    Args:
        argv: The words typed after the program name. ``None`` means "read them from the terminal";
            tests pass a list instead.
    """
    build_parser().parse_args(argv)
    # `run` is the only command so far. Fail loudly until the pipeline exists, so that a scheduled
    # job can never report success without having done anything.
    print(
        "permits-etl run: the pipeline isn't built yet (step 3 adds the download).", file=sys.stderr
    )
    return 1
