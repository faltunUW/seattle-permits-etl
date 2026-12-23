"""Lets the pipeline run as ``python -m permits_etl``, without the generated .exe file."""

import sys

from permits_etl.cli import main

if __name__ == "__main__":
    sys.exit(main())
