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

### D-17 · Step 4 changes how a value is written, never what it says (step 4, 2026-12-23)
- **Decision:** Staging fixes names, types, `N/A` and different spellings of one city. A 1900 date or a $25 billion
  cost stays as it is. Step 5 marks such values. This was also the user's prediction: "keep them and mark the problem".
- **Why:** Converting and judging are separate jobs. When a number looks wrong, we know which step to look in.

### D-18 · A value that can't be converted stops the run (step 4, 2026-12-23)
- **Decision:** An unreadable date or number, or a renamed column, is an error. It never quietly becomes empty.
- **Why:** The city's website already stores these columns as dates and numbers, so a bad one means something big
  changed. Turning it into an empty value would hide that.

### D-19 · The fingerprint is made from the cleaned values (step 4, 2026-12-23)
- **Decision:** SHA-256 of each permit's cleaned values, in a fixed column order.
- **Why:** Changing `Seattle` to `SEATTLE` isn't a real change to a permit, so it shouldn't look like one.
- **Side effect:** if we improve the cleaning rules, the affected permits count as changed and get updated. We want that.

### D-20 · Drop `location1` (step 4, 2026-12-23)
- **Why:** It repeats `latitude` and `longitude`. Checked on 193,856 permits: every pair is equal. The raw copy keeps it.

### D-21 · pandas to clean, Parquet to store (step 4, 2026-12-23)
- **Decision:** pandas does the cleaning, and pyarrow writes a Parquet file with a fixed type for every column.
- **Why:** A CSV forgets types, so every reader has to guess again. Parquet remembers that a zip code is text.

### D-22 · Five more problem flags (step 5, 2026-12-23)
- **Decision:** The user approved five flags on top of the four from Q4: issued before applied, completed before
  issued, negative days, invalid zip code, and cost over $1 billion.
- **Why:** Each one can spoil a result, such as an average review time. A flag deletes nothing and is easy to ignore.
- **Negative days** looks at all five day columns, not only the total: 1,560 permits instead of 83.

### D-23 · "Outside Seattle land" means more than 300 meters outside the city's land borders (step 5, 2026-12-23)
- **Name:** Chosen by the user instead of "outside Seattle". The 94 shapes stop near the shore, so they show land borders.
- **Decision:** A permit just outside the shapes has an empty neighborhood but isn't flagged.
- **Why:** 961 permits are in none of the shapes, but 953 of them are close by, many of them houseboats and docks.
  Flagging them all would wrongly say that Seattle's houseboats aren't in Seattle. In the data, the gap between the two
  groups runs from 261 to 445 meters.
- **Rejected:** Giving nearby permits the closest neighborhood. That's a guess, and we don't guess.
- **Limit:** A permit just across the city border isn't flagged. One with the city typed as King County is 90 meters away.
- **Note:** Q11 said no distances are needed. This one is measured on a flat map in meters (EPSG:32610) and not stored.

### D-24 · A point on a border gets one neighborhood (step 5, 2026-12-23)
- **Decision:** If a point touches two shapes, it gets the first name in the alphabet.
- **Why:** Otherwise the permit would appear twice. No permit is on a border today, but one could be next week.

### D-25 · GeoPandas for the map work, saved beside the staging table (step 5, 2026-12-23)
- **Decision:** The result is a GeoParquet file, `permits_spatial.parquet`, in the same dated staging folder.
- **Why:** GeoParquet stores the points and their coordinate system with the table. "Curated" is kept for the one merged
  table that step 6 makes.
- **For step 6:** the fingerprint covers only the cleaned values. If the shapes or the flag rules change, the
  fingerprint stays the same, so the merge must also notice changes in the columns added here.

### D-26 · Merge by permit number: add, update, keep (step 6, 2026-12-23)
- **Decision:** New permits are added, changed ones are replaced by the new version, and vanished ones are kept and
  marked (Q13). A permit that comes back loses its mark. This was also the user's prediction, apart from vanished ones.
- **What counts as changed:** a different fingerprint, neighborhood or flag. The fingerprint alone would miss a change
  in our own rules (D-25).

### D-27 · One final table, replaced only when something changed (step 6, 2026-12-23)
- **Decision:** The new table is written under a temporary name and then takes the old one's place. If a run adds,
  updates and deletes nothing, the file isn't touched.
- **Why:** There's always one complete table to use. The dated raw copies remain, so it can be rebuilt.
- **Limit:** Only the latest version of each permit is kept. Full change history is a stretch goal (Q13).

### D-28 · An older snapshot is refused (step 6, 2026-12-23)
- **Decision:** Merging a snapshot from before the table's last change is an error. So is a repeated permit number, or
  different columns.
- **Why:** Old data would quietly undo newer updates.
- **Side effect:** if a later step adds a column, the final table has to be rebuilt from the snapshots.

### D-29 · A check asks for the wrong rows (step 7, 2026-12-23)
- **Decision:** Each check is one `.sql` file that selects the rows that are wrong. No rows means it passed.
- **Why:** When a check fails, the answer already shows which permits to look at.
- **Known problems don't fail a check** if step 5 marked them. Otherwise every run would fail, and we'd stop looking.

### D-30 · The SQL files live inside the package (step 7, 2026-12-23)
- **Decision:** `src/permits_etl/checks/` instead of the planned `sql/checks/`.
- **Why:** They're part of the program. This way they're found from any folder, and are included when it's installed.

### D-31 · A failed check fails the run, but the database is kept (step 7, 2026-12-23)
- **Decision:** `load` ends with exit code 1 if any check fails. The database is saved anyway.
- **Why:** A scheduled job must stop before it shares bad data, but we need the database to find out what went wrong.
- **Always rebuilt:** each run starts from an empty database, so nothing old can stay behind. It takes about 3 seconds.

### D-32 · Data older than 8 days fails (step 7, 2026-12-23)
- **Decision:** The user's idea: check that the data is up to date. We compare today with the city's own update date.
- **Why 8:** the pipeline will run weekly, and one extra day leaves room for a late run.
- **Also from the user's prediction:** `load` checks the download's checksums again, so a file that was changed or
  damaged on our computer stops the run.
- **Limit:** this can't prove that the city's data is correct, only that it's recent and unchanged since we got it.

### D-33 · DuckDB's own map add-on (step 7, 2026-12-23)
- **Decision:** Use DuckDB's official `spatial` add-on for `ST_IsValid` and the other map functions.
- **Catch:** DuckDB downloads it from its website the first time, so the first run on a new computer needs internet.
- **Limit:** for a point, "valid" says little. So the check also compares each point with its latitude and longitude.

### D-34 · A failed step stops the run, a failed check doesn't (step 8, 2026-12-24)
- **Decision:** `run` does the steps in order. If one fails, it says which, why, and what wasn't run. If only a check
  fails, the other checks, the report and the map are still made, and the run ends with exit code 1.
- **The user's idea:** one problem shouldn't throw away the rest. That's possible for parts that don't need each other,
  such as the checks. The steps do need each other: without a cleaned table, there's nothing to put on the map.
- **Why not continue anyway:** the next step would find last week's file and use it, and the result would look new.
- **What is kept:** every finished step has saved its file, and the old final table stays as it was. Running again
  doesn't download today's data twice.

### D-35 · The report counts from the finished files (step 8, 2026-12-24)
- **Decision:** All numbers come from the database and the files, not from what each step said it did.
- **Why:** If a step had a mistake, its own count could have it too. It also means that a second run on the same day
  writes exactly the same report.
- **The row counts can fail the run** too, even if every check passed.

### D-36 · The map shows permits per square mile (step 8, 2026-12-24)
- **Decision:** Color shows permits per square mile. The report lists the 10 highest totals next to it.
- **Why:** On a map of totals, a large neighborhood looks busy just because it's large.
- **Fixed color groups:** the limits (1,000 to 6,000) never change, so maps from two weeks can be compared.
- **Tool:** matplotlib, through GeoPandas. The colors get steadily darker, so they also work for color-blind readers.

### D-37 · GitHub checks every push on three computers (step 9, 2026-12-24)
- **Decision:** ruff and all tests run on Linux with Python 3.12 and 3.13, and on Windows with 3.13.
- **Why these:** 3.12 is the oldest version we promise to support, and 3.13 is the one we develop on. The weekly job will
  run on Linux, and the user works on Windows.
- **Cost:** nothing. GitHub Actions is free for public repositories on its standard computers.

### D-38 · The check gets as few rights as possible (step 9, 2026-12-24)
- **Decision:** The job may only read the code. The two building blocks from other people are fixed to an exact version by
  its long code, not by a name such as `v7`.
- **Why:** A name can later point to different code. This matters even more from step 10, when a job logs in to AWS.
- **Catch:** updates don't arrive by themselves. We have to change the codes.

### D-39 · CI installs exactly what `uv.lock` says (step 9, 2026-12-24)
- **Decision:** `uv sync --locked`, which fails if `uv.lock` doesn't match `pyproject.toml`.
- **Why:** GitHub tests the same package versions as we use. A forgotten update of `uv.lock` is noticed at once.
- **Not included:** the real download. The tests use a pretend city, so a slow city website can't make the check fail.
  They do need the internet once, for DuckDB's map add-on (D-33).

### D-40 · Real AWS, with two spending alarms (step 10, 2026-12-24)
- **Decision:** Use a real AWS account. The user accepts a cost of about a cent a month.
- **The plan:** the free plan. The paid plan was clicked by mistake during the sign-up, but AWS shows "Free plan status"
  with $100 in credits. It can't charge the card. It closes the account after 6 months, unless we upgrade before that.
- **To limit the risk:** a budget alert at $5 and one for any spending above the free limits, MFA, and no access keys.

### D-41 · No access keys, not even on our own computer (step 10, 2026-12-24)
- **Decision:** The user signs in with `aws login`, which gives a pass for at most 12 hours. GitHub uses OIDC (Q8).
- **Why:** An access key works until someone deletes it, so a leaked key is a big problem. A pass ends by itself.

### D-42 · The role trusts one exact badge (step 10, 2026-12-24)
- **Decision:** Only the `main` branch of this repository, written with GitHub's numbers for the owner and the repository.
- **Why the numbers:** repositories made after 2026-07-15 use this new format, so rules from older tutorials don't match.
  The numbers never change. A stranger who takes over an old name can't get in.
- **What it may do:** list one bucket, and read and write under `raw/` and `curated/`. It can't delete anything.

### D-43 · The AWS account number stays out of the repository (step 10, 2026-12-24)
- **Decision:** The committed rule files say `ACCOUNT_ID` and `BUCKET_NAME`. The filled-in ones go to `private/`. GitHub
  keeps the real names as secrets.
- **Why secrets:** they aren't passwords, but this repository's logs are public, and GitHub hides secrets in them.

### D-44 · The new kind of AWS account, in Ohio (step 10, 2026-12-24)
- **Decision:** Use the account as AWS made it: the "new AWS experience", with files in Ohio (`us-east-2`). This replaces
  the region in Q9 (`us-west-2`).
- **Why:** AWS chooses the region for this kind of account. The storage prices are the same as in Oregon, and a weekly job
  doesn't notice the distance.
- **What gets simpler:** there's no root user to lock away, and no separate everyday login to make.

### D-45 · The bucket is the main copy (step 10, 2026-12-29)
- **Decision:** `run --target s3` starts by getting the table from the bucket, and it replaces the one on the computer. If
  the bucket is still empty, the table on the computer becomes the first one in the bucket.
- **Why:** GitHub's computers start empty. With two main copies, nobody would know which one is right.
- **Rejected:** comparing the two and merging them. That's a lot of code for something that rarely happens.

### D-46 · Only a table that passed every check goes online (step 10, 2026-12-29)
- **Decision:** the download is uploaded right away. The final table is uploaded at the end, and only if every check passed.
- **Why:** whoever reads the bucket always finds a good table. The download is still there, to find out what went wrong.
- **Catch:** if the city's data has a real problem for weeks, the table online gets old until we look at it.

### D-47 · Tests use a pretend AWS (step 10, 2026-12-29)
- **Decision:** `moto` runs a small pretend S3 on the same computer. The tests use pretend logins.
- **Why:** the tests are free, work without an account, and can't damage the real files. The real AWS is tried by hand once.

### D-48 · The weekly run (step 11, 2026-12-29)
- **Decision:** Mondays at 13:23 UTC, plus a button to start it by hand. Only on `main`, and never two at the same time.
- **Why weekly:** the city updates the data every day, but a week is often enough for this project. The freshness check
  allows 8 days.
- **No package cache:** this job can write to AWS, so it doesn't reuse files that another job has saved.
- **Catch:** GitHub pauses the schedule after 60 days without activity in the repository.

### D-49 · The role's ID is hidden in the logs too (step 11, 2026-12-29)
- **Decision:** a third secret, `AWS_ROLE_ID`. The weekly run stops if it's missing.
- **Why:** AWS's login step prints this ID, and the logs are public. It isn't a password, but the account number can be
  worked out from it, and we keep that out of the repository (D-43).
