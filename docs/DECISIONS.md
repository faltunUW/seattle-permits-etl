# Decisions

What we chose, why, and what we rejected. Newest at the bottom. Q1–Q15 are the planning questions, summarized in
[`PLAN.md`](PLAN.md) §2.

---

### D-01 · Seattle building permits as the one main source (Q1, 2026-12-22)
- **Why:** Permits change status over time, so the merge step has real updates to handle. `permitnum` is unique
  (194,950 of 194,950 rows on 2026-12-20). The data is public domain, updated daily, and feeds Project 3.
- **Rejected:** 311 requests (2.56M rows, planned for Project 4), US wildfires (no license listed), USGS
  earthquakes, Seattle crime reports, and Seattle fire 911 calls (few columns).

### D-02 · A full dated snapshot each run (Q2, 2026-12-22)
- **Decision:** Each run saves an untouched copy, then merges only new or changed permits into the final table.
- **Why:** Any result can be rebuilt from the original, and we can prove that reruns are safe.
- **Rejected:** Downloading only new records. It's faster, but a missed change would be hard to notice.

### D-03 · Three layers: raw → staging → curated (Q3, 2026-12-22)
- **Why:** When a number looks wrong, each layer can be checked to find where it went wrong. DuckDB holds the
  final table, and the checks are plain `.sql` files anyone can read.

### D-04 · Flag bad rows, never delete them (Q4, 2026-12-22)
- **Why:** Deleting the 46,329 permits with no application date would silently drop almost a quarter of the data.

### D-05 · One command plus a weekly GitHub job (Q5, 2026-12-22)
- **Rejected:** Airflow and Dagster. They coordinate many connected pipelines, and we have one.
- **Known catch:** GitHub pauses scheduled jobs in public repos after 60 days without activity.

### D-06 · AWS: private S3 storage with keyless login (Q7–Q10, 2026-12-22)
- **Decision:** Raw and curated files go to one private S3 bucket. GitHub logs in with OIDC, using a role that only
  this repo's `main` branch can use and that can only list, read and write in that bucket.
- **Why:** There is no stored key to leak. The weekly job also starts on an empty machine, so it needs somewhere
  to find last week's table.
- **Limits:** a $5 budget alert, and raw copies deleted after 90 days. The pipeline must always work without AWS.

### D-07 · Locations, dates and vanished permits (Q11–Q13, 2026-12-22)
- Locations are stored as latitude/longitude (EPSG:4326). No distances are measured in this project.
- Permit dates are plain dates; run times are UTC, so a laptop and GitHub's machines agree.
- A permit that disappears from the source is kept and marked, because deleting it would hide a change.

### D-08 · Add each package in the step that first needs it (step 1, 2026-12-22)
- **Decision:** The project starts with no runtime packages. `uv.lock` pins exact versions and is committed.
- **Why:** The history then shows why each package is there, and nothing unused is installed.

### D-09 · The pipeline can be started as `python -m permits_etl` (step 1, 2026-12-22)
- **Why:** Windows Smart App Control sometimes blocks generated `.exe` files, which stopped `pytest.exe` in
  pyography (E-007). Starting through Python, which is signed, avoids that. `permits-etl` still works where allowed.

### D-10 · Unfinished commands fail with a nonzero exit code (step 1, 2026-12-22)
- **Why:** Scheduled jobs decide success by the exit code. A placeholder that returned 0 would look like a
  successful run that did nothing.

### D-11 · A static map here, the interactive map in Project 3 (Q15, 2026-12-22)
- **Why:** One picture of permits by neighborhood also checks the coordinates and the neighborhood matching.

### D-12 · Interview notes stay private (2026-12-22)
- **Decision:** They go in `private/`, which git ignores, as settled in pyography (its D-32).

### D-13 · Save the CSV pages exactly as served (step 3, 2026-12-22)
- **Decision:** Permits are saved as the CSV pages the city sends, only compressed. Neighborhoods are GeoJSON.
- **Why:** In CSV every row has all 41 columns. In the city's JSON version, empty columns are left out of a row.

### D-14 · A snapshot is complete or it doesn't exist (step 3, 2026-12-22)
- **Decision:** Files go into a temporary folder that gets its real name only after every check passes: the row count
  matches the city's, no permit appears twice, and the city didn't update the data during the download.
- **Why:** A half-finished download that looks finished is worse than an error, because nobody notices it.

### D-15 · One snapshot per UTC day (step 3, 2026-12-22)
- **Decision:** A second run on the same day checks the existing files and downloads nothing.
- **Why:** Raw data is never overwritten. UTC (Q12) means evening runs in Seattle get the next day's date.

### D-16 · Download by code, not by hand (step 3, 2026-12-22)
- **Decision:** The user considered downloading the file manually and chose code.
- **Why:** The weekly job has nobody to click a button, and code checks that nothing is missing.
