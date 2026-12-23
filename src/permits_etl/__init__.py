"""permits_etl: a repeatable pipeline for Seattle's building permits."""

from importlib.metadata import version

# Read from the installed package, so pyproject.toml is the only place the version is written.
__version__ = version("permits-etl")
