# seattle-permits-etl

[![CI](https://github.com/faltunUW/seattle-permits-etl/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/faltunUW/seattle-permits-etl/actions/workflows/ci.yml)

A repeatable data pipeline that turns Seattle's public building permits into clean, checked, map-ready tables.

The city publishes about 195,000 permits, updated daily, with real-world problems: placeholder dates from 1900,
missing dates and missing coordinates. This pipeline downloads a dated copy, cleans it, tags each permit with its
neighborhood, flags every problem instead of hiding it, and checks the result with SQL. Running it twice never
creates duplicates.

> **Status:** complete. It runs by itself every Monday at GitHub, and keeps its files in a private AWS bucket. It also runs
> fully on your own computer with one command, and needs no AWS account for that.

## What it shows

| Skill | In this project |
|---|---|
| Data engineering | Raw, staging and curated layers. Weekly merges that never repeat a permit, and keep the ones that vanish |
| Geospatial | Map points, a spatial join with 94 neighborhoods, a density map, GeoParquet |
| Data quality | 9 problem flags, 6 SQL checks, and a report that accounts for every permit |
| Cloud | Private S3 bucket, a role with the fewest possible rights, and login without any stored password (OIDC) |
| Automation | Every push is tested on Linux and Windows. A weekly run publishes only data that passed every check |

**Result on 2026-12-29:** 195,088 permits, every check passed, and 38 seconds on an
empty computer at GitHub (it reused that day's download).

## Build progress

```
███████████████████░  97%   (11 of 12 steps done, last checks left)
```

Each of the 12 steps counts equally (about 8.3%). A step counts as done when its code, tests and hands-on tasks
are finished.

| # | Step | Status |
|---|---|---|
| 1 | Scaffold | ✅ Done |
| 2 | Source profile and data dictionary | ✅ Done |
| 3 | Extract: dated snapshot and manifest | ✅ Done |
| 4 | Stage: names, types, IDs, fingerprints | ✅ Done |
| 5 | Spatial: points, neighborhoods, flags | ✅ Done |
| 6 | Curate: merge without duplicates | ✅ Done |
| 7 | DuckDB and SQL checks | ✅ Done |
| 8 | One command, quality report and map | ✅ Done |
| 9 | CI on GitHub Actions | ✅ Done |
| 10 | AWS: S3 storage and keyless login | ✅ Done |
| 11 | Weekly scheduled run | ✅ Done |
| 12 | Wrap-up | 🔨 Last checks |

## The map

![Seattle building permits per square mile, by neighborhood](docs/images/permits_map.png)

Downtown has by far the most permits for its size. Made by the pipeline from the 2026-12-24 data.

## How it works

```mermaid
flowchart LR
    A[Seattle Open Data] --> B[Raw<br/>dated copy, never edited]
    B --> C[Staging<br/>clean names, types, dates]
    C --> D[Curated<br/>map points, neighborhoods, flags]
    N[94 neighborhoods] --> D
    D --> E[(DuckDB)]
    E --> F[SQL checks]
    F --> G[Quality report and map]
```

A [detailed flow chart](docs/pipeline.md) shows every step, including the private AWS S3 bucket. The pipeline also runs fully
on your own computer, with no AWS account. Every week, a [GitHub Actions job](.github/workflows/weekly.yml) runs the same command.

## Development

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12 or newer.

```bash
uv sync                               # create .venv and install the project plus dev tools
uv run python -m permits_etl run      # do everything: download, clean, merge, check and report (under a minute)
```

The result is `data/permits.duckdb`, plus a quality report and a map in `data/report/`. You can also do one step at a
time:

```bash
uv run python -m permits_etl extract  # download today's data (about 30 seconds, 19 MB)
uv run python -m permits_etl stage    # clean it: names, dates and numbers (about 7 seconds)
uv run python -m permits_etl spatial  # add map points, neighborhoods and problem flags (about 4 seconds)
uv run python -m permits_etl curate   # merge it into the final table (about 1 second)
uv run python -m permits_etl load     # put it in a database and check it with SQL (about 3 seconds)
uv run python -m permits_etl run --target s3  # do everything, and keep the files in AWS too
uv run python -m permits_etl cloud    # ask the table in AWS how many permits it has
uv run python -m pytest               # run the tests
uv run ruff check .                   # lint
uv run ruff format .                  # format
```

## Data

[Seattle Building Permits](https://data.seattle.gov/d/76t5-zqzr) (public domain) and the City of Seattle's
Neighborhood Map Atlas boundaries (ODC PDDL). No data is stored in this repository; the pipeline downloads it.
See the [source profile](docs/SOURCE.md) and the [data dictionary](docs/DATA_DICTIONARY.md).

## How this was built

Developed with AI pair-programming (Claude Code); design decisions documented in [`docs/`](docs/).
See [`docs/DECISIONS.md`](docs/DECISIONS.md) for the reasoning and [`docs/PLAN.md`](docs/PLAN.md) for the full plan.

## License

[MIT](LICENSE)
