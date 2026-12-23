# Project 02 — Automated Geospatial ETL Pipeline (Seattle Building Permits)

> **Status:** Planning complete (2026-12-22). Step 1 done; step 2 is next. See `JOURNAL.md`.
> Source: `Industry_Portfolio_12_Projects_Learning_Order.pdf`, page 2 of 12, in `../../00-geoai-portfolio/`.
> **Addition approved by the user on 2026-12-20:** an AWS cloud layer, with an S3 data lake and GitHub Actions → AWS login via OIDC. This is not in the PDF; it is covered in §4.

---

## 1. What this project is

A batch pipeline that turns messy public permit records into validated, queryable analytical tables, and that can be rerun safely at any time.

**The brief, from the PDF:** "Turn messy public spatial records into validated, queryable analytical tables using a repeatable data pipeline."

- **Format:** A batch data-engineering system with extract, transform and load steps, quality checks and scheduled runs.
- **Time budget:** 10–15 hours for the PDF scope, plus about 2–3 hours for the AWS layer, so about 12–18 hours in total.
- **Roles it targets:** Data Engineer, Analytics Engineer, GIS Data Engineer, plus "cloud experience" lines in job posts.
- **Reused later by:**
  - Project 3, the dashboard, reads the curated permits table.
  - Project 12, the integrated app, can read the same S3 data lake.
- **One-week scope limit, from the PDF:** one source dataset plus one optional geographic lookup. This is not a production-scale streaming platform.

**What you will produce, from the PDF:**
- a reproducible ETL repository with raw-to-curated outputs
- SQL queries
- a data dictionary
- a QA report
- a pipeline diagram

**What you will learn:** ETL, spatial schemas, data lineage, SQL, file formats, automated validation and idempotency. With the AWS addition you also learn S3, IAM least privilege and OIDC.

---

## 2. Settled decisions

These are carried from the portfolio level (settled 2026-11-23) or decided on 2026-12-20.

| Topic | Decision |
|---|---|
| Pacing | **One project at a time.** The user decides when to move on. |
| Who codes | **Learning mode.** Claude writes the code; the user studies it. The same hands-on loop as Project 1 applies (§5). |
| Repos | One public GitHub repo per project, linked from the hub repo (`00-geoai-portfolio`). |
| Docs | `README.md`, `docs/PLAN.md`, `docs/DECISIONS.md`, `docs/JOURNAL.md`, `docs/WALKTHROUGH.md` and `docs/TROUBLESHOOTING.md`. Interview notes stay in `private/`, which git ignores. |
| Tooling | `uv`, Python ≥3.12 (develop on 3.13), `ruff`, `pytest` and GitHub Actions. |
| Data in git | **Never.** Data is fetched by the pipeline. Only small test fixtures are committed. |
| Geography | Seattle. |
| AI disclosure | README line: "Developed with AI pair-programming (Claude Code); design decisions documented in docs/". |
| **Cloud (2026-12-20)** | **Add AWS:** an S3 data lake, and CI that logs in to AWS by **OIDC** with a least-privilege IAM role. There are **no stored AWS keys** anywhere. The pipeline must also run fully **locally** without AWS (§4). |
| **Q1 Dataset (2026-12-22)** | **Seattle Building Permits** as the one main source, plus the 94 Neighborhood Map Atlas polygons as the lookup. Why: permits change status over time (so the merge step has real updates), `permitnum` is unique, the size is manageable, it is public domain, and it feeds Project 3. Considered and rejected: 311 requests (2.56M rows, planned for Project 4), US wildfires (434,125 rows, no license listed), USGS earthquakes (189,384 rows at M4.5+ since 2000), Seattle crime reports (1.58M), Seattle fire 911 calls (2.24M, few columns). |
| **Q2 Extract (2026-12-22)** | **Full dated snapshot each run**, paged with a fixed order, saved to `raw/snapshot_date=…/` and never modified. Only new or changed records (found by `permitnum` plus a content fingerprint) are merged into curated. Why: any result can be rebuilt from the original, and safe reruns can be proven. Cost: about 21 MB per snapshot gzipped (estimated from a 5,000-row sample). Incremental extract is a stretch goal. |
| **Q3 Storage (2026-12-22)** | **Three layers:** raw → staging → curated GeoParquet, with curated loaded into one DuckDB file and the checks kept as `.sql` files. Why: a wrong number can be traced layer by layer, and the layout is a familiar one to data teams. |
| **Q4 Bad rows (2026-12-22)** | **Flag, never delete.** Columns `flag_placeholder_date`, `flag_missing_coords`, `flag_outside_seattle`, `flag_duplicate_id`; the QA report counts each. Why: deleting the 46,329 rows with no `applieddate` would silently drop almost a quarter of the data. |
| **Q5 Running (2026-12-22)** | **Plain Python CLI** (`uv run permits-etl run`) plus a **weekly GitHub Actions job** that runs the same command. No Airflow or Dagster, because there is only one pipeline. Known catch: GitHub pauses scheduled workflows in public repos after 60 days without activity. |
| **Q6 Repo (2026-12-22)** | Public GitHub repo **`seattle-permits-etl`** (name free on the user's account, checked 2026-12-22), **MIT** license, built in `02-seattle-permits-etl/`. |
| **Q7 What goes to S3 (2026-12-22)** | Raw snapshots (gzipped) and the curated GeoParquet. The DuckDB file stays local; the QA report is a CI download. Uploads use `boto3`; reads use DuckDB `httpfs`. |
| **Q8 AWS login (2026-12-22)** | GitHub **OIDC** → one IAM role, trusted only for this repo's `main` branch, allowed only `s3:ListBucket`, `s3:GetObject` and `s3:PutObject` on this one bucket. No stored keys. |
| **Q9 Region and cost (2026-12-22)** | `us-west-2`; a $5 monthly budget alert (it warns, it does not stop spending); a lifecycle rule deletes raw snapshots after 90 days. Trade-off: no rebuilding from S3 snapshots older than that. |
| **Q10 AWS setup (2026-12-22)** | The user creates the account and its security settings, then runs AWS CLI commands explained in `docs/AWS_SETUP.md`. Infrastructure as code waits for Project 12. |
| **Q11 CRS (2026-12-22)** | Curated geometry is stored in **EPSG:4326** (latitude/longitude). No distance math is needed in this project. |
| **Q12 Dates (2026-12-22)** | Permit dates are plain dates; fetch and run times are UTC. |
| **Q13 Vanished permits (2026-12-22)** | Kept and marked `is_deleted_in_source = true` with the snapshot date. Full change history (SCD type 2) is a stretch goal. |
| **Q14 Working style (2026-12-22)** | Same hands-on loop, progress bar and error log as Project 1 (§5). |
| **Q15 Map (2026-12-22)** | One **static** map image of permits by neighborhood, made by the pipeline for the README and QA report. The interactive map stays in Project 3. |

---

## 3. Data (rechecked live 2026-12-20)

### Main source: Seattle Building Permits

- **Endpoint:** Socrata dataset `76t5-zqzr`, `https://data.seattle.gov/resource/76t5-zqzr.json`.
- **Size:** 194,950 rows, of which 193,798 have coordinates. It was 194,449 on 2026-11-23, so it grows by a few hundred rows a week.
- **License and freshness:** Public Domain. Updated daily; the last update was 2026-12-19.
- **Columns:** 41, including:
  - ID: `permitnum`
  - permit type: `permitclass`, `permitclassmapped`, `permittypemapped`, `permittypedesc`
  - dates: `applieddate`, `issueddate`, `completeddate`, `expiresdate`
  - status and value: `statuscurrent`, `estprojectcost`
  - housing: `housingunits`, `housingunitsadded`, `housingunitsremoved`
  - location: `latitude`, `longitude`, `zoning`, `originaladdress1`
  - review timings: `totaldaysplanreview`, `numberreviewcycles`
- **Stable ID:** `permitnum` is unique (194,950 distinct values in 194,950 rows; checked 2026-12-20).
- **Known messes, which become the quality flags:**
  - 21 rows have `applieddate` before 1901 (placeholder 1900-01-01 dates).
  - 46,329 rows have a null `applieddate`.
  - 1,152 rows have no coordinates.
  - Real data starts around 2005.
- **Paging gotcha:** request pages with a fixed `$order` (for example `:id`), or rows can repeat or go missing between pages.

### Geographic lookup: Neighborhood Map Atlas Neighborhoods

- **Endpoint:** `https://services.arcgis.com/ZOyb2t4B0UYuYNYH/arcgis/rest/services/nma_nhoods_sub/FeatureServer/0`
- **Contents:** 94 polygons, with the fields `L_HOOD` and `S_HOOD`. License ODC PDDL. Rechecked 2026-12-20.
- **Gotcha:** cache it locally, because the City sometimes re-hosts these layers.

The full list of sources for all projects is in `../../00-geoai-portfolio/data-sources-verified-2026-11-23.md`.

---

## 4. Cloud layer: AWS S3 + OIDC (approved 2026-12-20)

**Why:** "AWS/GCP/Azure experience" is one of the most common lines in data-engineering job posts. Landing data in S3, with keyless CI authentication, is the most common real-world version of that pattern, and it is small and cheap.

**The idea, details in §2, Q7–Q10:**

```
GitHub Actions (weekly) ──OIDC──▶ IAM role (only this repo, only this bucket)
        │
        ▼
  pipeline run ──▶ s3://<bucket>/raw/snapshot_date=YYYY-MM-DD/...      (as downloaded; never modified)
                └─▶ s3://<bucket>/curated/permits.parquet              (GeoParquet)
                                   ▲
              DuckDB (httpfs) queries it directly from S3
```

- **Local mode is the default.** `--target local` writes to `data/` and needs no AWS. `--target s3` also uploads to the bucket. Anyone who clones the repo can run it, and the project still works if the AWS account lapses.
- **What the user does themselves:** Claude never handles credentials, payment details or console sign-ins.
  - Create the AWS account.
  - Turn on MFA (two-step login) for the root user.
  - Create a separate everyday admin login for themselves.
  - Set a budget alert.
  - Install and configure the AWS CLI.
- **Why the weekly job needs S3:** every GitHub Actions run starts on an empty machine. To merge into the existing curated table, the job must first read last week's curated file from S3, then write the updated one back.
- **Safety rules:**
  - Never create root access keys.
  - No public buckets.
  - The bucket blocks all public access.
  - The CI role can reach only this one bucket, and only from this repo.
- **Expected cost:** under $0.10 a month. The data is tens of MB, and S3 does not charge for uploads into it. The budget alert is the safety net.
- **Free tier:** AWS changed its free tier in 2025 to credits for new accounts. Check the current terms when signing up.

---

## 5. Implementation steps (learning order)

Every step uses the same **hands-on loop** as Project 1:

1. **Predict.** The user says how they would approach the step.
2. **Build.** Claude builds the step and writes its `WALKTHROUGH.md` section.
3. **Write tests.** The user writes some of the tests from English descriptions.
4. **Run.** The user runs `uv run python -m pytest` and `uv run ruff check .` themselves.
5. **Find the bug.** The user finds one planted bug.
6. **Quiz.** Claude writes a reference quiz with key-point answers in `JOURNAL.md`. The user is never quizzed directly.
7. **Next.** Claude builds the next step only when the user says "next".

Steps with little code use the parts of the loop that fit.

The PDF's 5 steps map onto these 12 build steps:

1. **Scaffold.**
   - `uv init` an app package, set up the CLI entry point, ruff, pytest, `.gitignore` and the license.
   - Make the first commit and create the GitHub repo.
2. **Source profile** (PDF step 1).
   - Write `docs/SOURCE.md`: schema, update frequency, license, geographic extent and known messes.
   - Write the first half of the data dictionary.
3. **Extract** (PDF step 2).
   - Download a paged, ordered snapshot into `raw/snapshot_date=…/`. It is never modified afterwards.
   - Write a manifest with the row count, a SHA-256 checksum, the fetch time and the source's last-updated time.
4. **Stage.**
   - Rename columns to snake_case and set proper types.
   - Parse timestamps.
   - Add a stable `record_id` (`permitnum`) and a content fingerprint, a hash of each record's contents used to spot changes.
5. **Spatial** (PDF step 3).
   - Build point geometry from latitude and longitude, and set the CRS.
   - Tag each permit with its neighborhood (spatial join).
   - Add the quality flags: missing coordinates, placeholder dates, outside Seattle, duplicate IDs.
6. **Curate and merge.**
   - Write curated GeoParquet with an **idempotent** merge: a rerun inserts new records, updates changed ones and creates no duplicates.
7. **Load and SQL checks** (PDF step 4).
   - Load into a DuckDB file.
   - `.sql` checks for uniqueness, null rates, date ranges and geometry validity (`ST_IsValid`).
8. **One command and QA report** (PDF step 5).
   - `uv run permits-etl run` does the whole workflow.
   - It writes a Markdown QA report showing where every row went and that SQL counts match the exports.
   - It draws the static map of permits by neighborhood (Q15).
9. **CI.** A GitHub Actions workflow runs lint and tests on every push.
10. **AWS: S3 and OIDC.** The user creates the account and the safety guardrails first.
    - Create the bucket and the IAM role and policy (§4).
    - Add `--target s3`.
    - DuckDB queries the curated file directly from S3.
11. **Scheduled run.** A weekly GitHub Actions job:
    - logs in by OIDC
    - runs the pipeline
    - uploads to S3
    - attaches the QA report to the run as a downloadable file
12. **Wrap-up.**
    - Pipeline diagram (Mermaid), completed data dictionary and README.
    - Interview notes in `private/` (not on GitHub).
    - Update the hub repo entry.

**Progress bar:** same rule as Project 1. There are 12 equal steps of about 8.3% each, with partial credit inside a step: build about 60%, the user's tests about 20%, bug hunt about 20%.

---

## 6. Validation and definition of done

From the PDF, plus the cloud layer:

- [ ] **Idempotent:** rerunning on the same snapshot changes nothing and creates no duplicate records. A test proves it.
- [ ] **Every row accounted for:**
  - raw count = curated count + documented exclusions (expected to be 0, because rows are flagged, not deleted)
  - each flag is counted in the QA report
- [ ] **SQL counts match the exported files.**
- [ ] Raw snapshots are byte-identical to what was downloaded (checksums in the manifest).
- [ ] One documented command reruns everything and writes the QA report.
- [ ] Tests pass locally and in CI.
- [ ] Data dictionary, pipeline diagram and SQL checks are in the repo.
- [ ] **Cloud:**
  - The weekly job has run successfully at least once, using OIDC with no stored keys.
  - The bucket is private.
  - The IAM policy is limited to one bucket and is documented.
  - `--target local` still works with no AWS at all.
- [ ] `README`, `DECISIONS.md`, `JOURNAL.md`, `WALKTHROUGH.md` and `TROUBLESHOOTING.md` are complete.

---

## 7. Planned repo layout

```
02-seattle-permits-etl/
├── pyproject.toml
├── README.md
├── src/permits_etl/
│   ├── cli.py            # `permits-etl run --target local|s3`
│   ├── __main__.py       # lets `python -m permits_etl` work
│   ├── extract.py        # paged Socrata snapshot + manifest
│   ├── stage.py          # names, types, record_id, fingerprint
│   ├── spatial.py        # geometry, CRS, neighborhood join, flags
│   ├── curate.py         # idempotent merge -> GeoParquet
│   ├── load.py           # DuckDB load + run SQL checks
│   ├── report.py         # QA report
│   └── storage.py        # local vs S3 target
├── sql/checks/*.sql      # uniqueness, null rates, date ranges, geometry validity
├── tests/ (fixtures/ = tiny hand-made samples, committed)
├── data/                 # git-ignored: raw/, curated/, permits.duckdb
├── docs/
│   ├── PLAN.md  DECISIONS.md  JOURNAL.md  WALKTHROUGH.md  TROUBLESHOOTING.md
│   ├── SOURCE.md  DATA_DICTIONARY.md  AWS_SETUP.md  pipeline.md (diagram)
└── .github/workflows/    # ci.yml, scheduled-run.yml
```

---

## 8. Open questions

**None.** All 15 questions (Q1–Q15) were settled with the user on 2026-12-22, in four rounds. The answers and reasons are in §2.

---

## 9. Out of scope

- Streaming or real-time ingestion, Kafka, Airflow or Dagster
- More than one source dataset, plus the neighborhood lookup
- A dashboard (that is Project 3)
- Infrastructure as code (Project 12), Lambda (Project 8), and Glue, Athena or Redshift
- Public data hosting from S3

---

## 10. Environment facts

- Rechecked 2026-12-20:
  - Permits API and neighborhood layer live; counts in §3.
- Last confirmed 2026-11-23; recheck at scaffold:
  - Windows 11, Python 3.13, `uv`, `git`.
  - `gh` 2.105.0, logged in.
- Not yet set up:
  - AWS account
  - AWS CLI
  - budget alert
