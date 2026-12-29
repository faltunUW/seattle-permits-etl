# Walkthrough

A study guide to the code, one section per build step.

---

## Step 1 · Scaffold

**Goal:** an empty but real program that installs, starts, and is tested, so later steps only add pipeline code.

| File | Job |
|---|---|
| `pyproject.toml` | The one config file: details, packages, build, ruff and pytest settings |
| `uv.lock` | The exact version of every package, so every computer gets the same setup |
| `src/permits_etl/__init__.py` | Makes the folder a package and reads its version |
| `src/permits_etl/cli.py` | Reads what you type and decides what to run |
| `src/permits_etl/__main__.py` | Makes `python -m permits_etl` work |
| `tests/test_cli.py` | Checks that the program starts and answers correctly |
| `.gitattributes` | Stores files with the same line endings on every computer |

### What's different from pyography

pyography is a **library**: other code imports it. This is an **application**: someone runs it. So it has a
command line, exit codes, and later a schedule.

### From typing a command to running code

1. You type `uv run python -m permits_etl run`.
2. Python finds the package and runs `__main__.py`, which calls `main()`.
3. `argparse`, Python's built-in tool for reading commands, checks that `run` is a real command. It also writes
   the `--help` text and stops with code 2 when the input is wrong.
4. `main()` returns an exit code, and `sys.exit()` hands it to the terminal.

### Lines worth knowing

```python
print("...", file=sys.stderr)
```
Programs have two output channels: `stdout` for results and `stderr` for problems. Keeping errors on `stderr`
means they never get mixed into results saved to a file.

```toml
[project.scripts]
permits-etl = "permits_etl.cli:main"
```
"Create a command called `permits-etl` that calls `main` in `permits_etl/cli.py`."

📖 [argparse tutorial](https://docs.python.org/3/howto/argparse.html) ·
[uv projects](https://docs.astral.sh/uv/concepts/projects/)

---

## Step 3 · Extract

**Goal:** an exact, dated copy of the source data that we can prove is complete.

All the code is in `src/permits_etl/extract.py`. Read it in this order:

| Function | Job |
|---|---|
| `extract` | The whole story: skip if today's copy exists, download, check, then give the folder its real name |
| `_download_permits` | Gets the pages and checks them |
| `_download_neighborhoods` | Gets the 94 shapes and checks them |
| `verify_snapshot` | Compares every file with its checksum |
| `_get`, `_save`, `_sha256` | Small helpers: download, compress and save, calculate a checksum |

### What can go wrong, and what catches it

| Problem | Protection |
|---|---|
| The server is busy for a moment | `make_session` retries up to 5 times, waiting longer each time |
| Rows repeat or go missing between pages | A fixed order, plus a check for repeated permit numbers |
| The download stops early | The row count must equal the city's own count |
| The city updates the data while we download | Its last-updated time is compared before and after |
| The map service reports an error as "200 OK" | We count the shapes instead of trusting the status |
| The program crashes halfway | Only a hidden `.partial-` folder is left, never a real snapshot |
| Someone edits a raw file later | Its checksum no longer matches |

### Lines worth knowing

```python
query = {"$limit": page_size, "$offset": offset, "$order": ":id"}
```
"Skip `offset` rows, then give me the next `page_size`, always sorted the same way." `:id` is the city's internal row
number.

```python
partial.rename(folder)
```
The very last line of work. Renaming is one quick action, so the snapshot appears all at once or not at all.

```python
def extract(data_dir, session=None, now=None, page_size=PAGE_SIZE)
```
The optional inputs exist for the tests. They pass in a pretend city website and a fixed date, so the tests take under
a second and never touch the internet.

📖 [Socrata paging](https://dev.socrata.com/docs/paging.html) · [requests](https://requests.readthedocs.io/) ·
[pytest fixtures](https://docs.pytest.org/en/stable/how-to/fixtures.html)

---

## Step 4 · Stage

**Goal:** one tidy table with clear names and real types, without losing a single permit.

All the code is in `src/permits_etl/stage.py`. Read it in this order:

| Part | Job |
|---|---|
| `COLUMNS` | The list of all 40 columns we keep: old name, new name, kind of value. Most of the step is this list |
| `stage` | The whole story: read the pages, clean them, count the permits, save the file |
| `clean` | Fixes the text, converts every column, sorts, and adds `record_id` and `fingerprint` |
| `_convert` | Turns one column of text into numbers, dates or yes/no, or stops with an error |
| `_fingerprints` | Makes one short code per permit from its values |

### One permit, before and after

| Before (all text) | After |
|---|---|
| `applieddate` = `"2024-03-05T00:00:00.000"` | `applied_date` = 2024-03-05, a real date |
| `estprojectcost` = `"30000.0000"` | `est_project_cost` = 30000.0, a real number |
| `dependentbuilding` = `"0"` | `dependent_building` = false |
| `permitclass` = `"N/A"` | `permit_class` = empty |
| `originalcity` = `"SEATLLE"` | `original_city` = `SEATTLE` |

**Why types matter:** as text, `"9"` is bigger than `"10"`, because text is compared letter by letter. Sorting costs or
finding the newest date only works reliably with real numbers and dates.

### Lines worth knowing

```python
pd.read_csv(page, dtype=str, keep_default_na=False)
```
"Read everything as text and don't guess." If pandas guessed, a zip code column with empty cells would turn into
numbers like `98118.0`.

```python
json.dumps(row, default=str)
```
Writes the values as one line of text before the fingerprint is calculated. The quotes and commas keep the values
apart, so `"ab", "c"` and `"a", "bc"` give different codes.

```python
partial.replace(path)
```
The same trick as in step 3: write under a temporary name, then rename. Here an older file is replaced, which is safe,
because staging can always be rebuilt from raw.

📖 [pandas: reading CSV](https://pandas.pydata.org/docs/user_guide/io.html#csv-text-files) ·
[pandas: missing data](https://pandas.pydata.org/docs/user_guide/missing_data.html) ·
[What is Parquet?](https://parquet.apache.org/docs/overview/)

---

## Step 5 · Spatial

**Goal:** every permit has a point on the map, the neighborhood it's in, and a mark for each problem.

All the code is in `src/permits_etl/spatial.py`. Read it in this order:

| Function | Job |
|---|---|
| `add_spatial` | The whole story: read, add points, add neighborhoods, add flags, check, save |
| `read_neighborhoods` | Reads the 94 shapes and checks that each has a name and a proper outline |
| `add_points` | Turns latitude and longitude into a point |
| `add_neighborhoods` | Finds which shape each point is in |
| `add_flags` | One line per problem. Each line is a yes/no question about every permit |
| `_is_outside` | Measures how far a point is from the city's land borders |

### How a spatial join works

A normal join matches rows with the same value, such as the same ID. A spatial join matches rows by **place**: "which
shape is this dot in?" Think of dropping pins on a paper map and reading the name printed under each pin.

Comparing 193,856 dots with 94 shapes one by one would take about 18 million checks. GeoPandas first draws a simple
rectangle around each shape and skips every shape whose rectangle doesn't contain the dot. That's a **spatial index**.

### Lines worth knowing

```python
gpd.points_from_xy(longitude, latitude)
```
Longitude comes **first**. We say "latitude, longitude", but map software wants x (left-right) before y (up-down).
Swapping them is one of the most common mistakes in map work.

```python
matches = matches[~matches.index.duplicated()]
```
`~` means "not". "Keep only the rows that aren't a repeat." This protects us from a dot on a border.

```python
"flag_negative_days": (days < 0).any(axis=1),
```
`days < 0` asks the question in all five columns. `.any(axis=1)` looks along each row: "is at least one answer yes?"

```python
found.fillna(False).astype(bool)
```
"Is an empty date before 1901?" has no answer. We turn "no answer" into "no", so every flag is a clear yes or no.

📖 [GeoPandas: spatial joins](https://geopandas.org/en/stable/docs/user_guide/mergingdata.html#spatial-joins) ·
[GeoPandas: projections](https://geopandas.org/en/stable/docs/user_guide/projections.html) ·
[GeoParquet](https://geoparquet.org/)

---

## Step 6 · Curate

**Goal:** one final table that can be updated every week without repeating or losing a permit.

All the code is in `src/permits_etl/curate.py`. Read it in this order:

| Function | Job |
|---|---|
| `curate` | The whole story: find the newest snapshot, merge it, save if something changed |
| `merge_permits` | The heart of the step: sorts permits into groups and combines the two tables |
| `_is_different` | Compares the old and new version of each permit |
| `_check` | Stops the merge if the input can't be trusted |
| `_with_history` | Adds the four empty history columns |

### The groups

Think of updating a contact list from a new full list.

| Permit is in | What happens | Counted as |
|---|---|---|
| Only the new list | Add it | added |
| Both, and something differs | Take the new version | updated |
| Both, and nothing differs | Nothing | (not counted) |
| Only the old list | Keep it and mark it | deleted, the first time only |

Adding and updating in one go is called an **upsert** (update + insert).

**Idempotent** means that doing it twice gives the same result as doing it once. An elevator button is idempotent:
pressing it again doesn't call a second elevator. Here, a second run says `0 added, 0 updated, 0 deleted`.

### Lines worth knowing

```python
is_known = new.index.isin(old.index)
```
"For each permit in the new list, is its number also in the old list?" The index holds the permit numbers.

```python
different = (before != after).fillna(False).astype(bool)
return (different | (before.isna() != after.isna())).any(axis=1)
```
Comparing with an empty value gives no answer, so the second line also asks: "is one of them empty and the other not?"
Without it, a permit that lost its neighborhood would look unchanged.

```python
if len(table) != len(old) + len(added) or table["record_id"].duplicated().any():
```
A last check before saving. The final table must have every old permit plus the new ones, each exactly once.

📖 [pandas: merging and concatenating](https://pandas.pydata.org/docs/user_guide/merging.html) ·
[pandas: indexing with loc](https://pandas.pydata.org/docs/user_guide/indexing.html)

## Step 7 · DuckDB and SQL checks

**Goal:** put the final table in a database, and let SQL look for problems.

**DuckDB** is a database in one file. There's no server to start and no password. **SQL** is the language for asking a
database questions.

| File | Job |
|---|---|
| `src/permits_etl/load.py` | Builds the database and runs every check |
| `src/permits_etl/checks/*.sql` | One question per file |

In `load.py`, read `load` first (the whole story), then `run_checks`.

### The six checks

| File | It looks for |
|---|---|
| `permit_appears_once` | A permit number that's there twice |
| `row_count_matches_download` | More or fewer permits than the city sent |
| `data_is_up_to_date` | Data the city hasn't updated for more than 8 days |
| `important_columns_are_filled` | A column that's suddenly much emptier than usual |
| `dates_make_sense` | A date after the download, or before 1901 and not marked |
| `map_points_are_valid` | A missing or wrong map point |

A check works like a smoke detector: it's silent when all is well. It asks for the **wrong** rows, so an empty answer is
good news.

### SQL words worth knowing

| Word | Meaning |
|---|---|
| `SELECT` | Which columns to show |
| `FROM` | Which table to look in |
| `WHERE` | Keep only the rows for which this is true |
| `GROUP BY` | Make one pile per value |
| `HAVING` | Like `WHERE`, but for the piles |
| `count(*)` | How many rows |
| `<>` | Is different from (Python's `!=`, which also works in DuckDB) |
| `=` | Is the same as (Python's `==`) |

### Lines worth knowing

```sql
GROUP BY record_id
HAVING count(*) > 1;
```
"Make one pile per permit number, and show only the piles with more than one permit."

```sql
WHERE checked_on - city_updated_on > 8;
```
Subtracting two dates gives a number of days. This keeps the row only if the data is more than 8 days old.

```python
checks.append(Check(file.stem, question, database.execute(sql).fetchall()))
```
`execute` runs the SQL, and `fetchall` brings back every row it found. `file.stem` is the file's name without `.sql`.

📖 [DuckDB: SQL introduction](https://duckdb.org/docs/stable/sql/introduction)

## Step 8 · One command, quality report and map

**Goal:** do the whole job with one command, and get one page that says whether the data can be trusted.

| File | Job |
|---|---|
| `src/permits_etl/run.py` | Does the six steps in order, and explains what went wrong if one fails |
| `src/permits_etl/report.py` | Writes the report and draws the map |

### If something goes wrong

| What failed | What `run` does | Exit code |
|---|---|---|
| Nothing | Writes the report and the map | 0 |
| A check | Finishes the other checks, the report and the map | 1 |
| A step | Stops, and names the step and the reason. Finished work is kept | 1 |

The steps are like dominoes: each one needs the one before it. The checks are like separate smoke detectors: one going
off doesn't stop the others.

### Read `report.py` in this order

| Function | Job |
|---|---|
| `write_report` | The whole story |
| `count_rows` and `RowCounts.match` | Was a permit lost between two steps? |
| `_count_changes` | What's new, updated and removed in this snapshot |
| `add_density` and `draw_map` | The map |
| `_build_text` | Puts the page together |

### Lines worth knowing

```python
_do("stage", lambda: stage(data_dir))
```
`lambda:` means "do this later". It hands the step over without starting it, so that `_do` can start it and catch its
errors.

```python
raise RunError("\n".join(message)) from error
```
Makes a clear error for the user, and `from error` keeps the original one attached for finding the bug.

```python
return len(same_snapshot) == 1 and len(same_table) == 1
```
A set keeps each value once. If all the counts are equal, only one value is left.

```sql
count(*) FILTER (WHERE deleted_since = snapshot_date)
```
Counts only the rows for which the condition is true. One query can then count several things.

📖 [GeoPandas: making maps](https://geopandas.org/en/stable/docs/user_guide/mapping.html) ·
[Python: errors and exceptions](https://docs.python.org/3/tutorial/errors.html)

## Step 9 · CI on GitHub Actions

**Goal:** every push is checked by clean computers at GitHub, so a mistake can't hide on ours.

**CI** means continuous integration: checking every change right away, automatically. The whole step is one file,
`.github/workflows/ci.yml`. GitHub reads every file in that folder.

### Why another computer?

Think of a recipe that works in your own kitchen. A friend tries it at home and finds that you forgot to write down the
salt, because it was already on your counter. A clean computer finds the same kind of mistake: a file that was never
committed, a package that was never listed, or something that only works on Windows.

### Words in the file

| Word | Meaning |
|---|---|
| `on` | When to run: at a push, a pull request, or a click on the button |
| `jobs` | What to do. We have one job, called `check` |
| `runs-on` | Which kind of computer. `ubuntu` is a kind of Linux |
| `matrix` | Do the same job on several computers |
| `steps` | The commands, one after the other. If one fails, the rest is skipped |
| `uses` | A ready-made step that someone else wrote |
| `run` | A command, exactly as we type it in the terminal |
| `permissions` | What the job may do. Ours may only read |

### Lines worth knowing

```yaml
fail-fast: false
```
"If one computer fails, let the others finish." The same idea as our SQL checks: they don't need each other.

```yaml
- run: uv sync --locked
```
Installs exactly the versions in `uv.lock`, and fails if that file is out of date.

### How does GitHub know that something failed?

By the **exit code**. Every program ends with a number: 0 means success, anything else means failure. `pytest` and `ruff`
do this too, just like our own `permits-etl`.

📖 [GitHub Actions: workflow syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax) ·
[uv: using uv in GitHub Actions](https://docs.astral.sh/uv/guides/integration/github/)

## Step 10 · AWS storage

**Goal:** keep the files in a private place online, so that a computer that starts empty can continue where the last one
stopped. A picture of the whole system: [`pipeline.md`](pipeline.md).

### Why do we need it?

Think of a rented desk that's cleared every evening. If you want to continue tomorrow, you need a locker. GitHub's
computers are the desk, and the S3 bucket is the locker.

### What's new

| File | Job |
|---|---|
| `src/permits_etl/storage.py` | Everything that talks to the bucket |
| `src/permits_etl/run.py` | Three more steps when there's a bucket: fetch, upload raw, upload table |
| `src/permits_etl/cli.py` | Two new things to type: `run --target s3` and `cloud` |
| `tests/test_storage.py` | Tests with a pretend AWS, so they never touch the real one |

### What a `Bucket` can do

| Function | In plain words |
|---|---|
| `fetch` | Take last week's table out of the locker |
| `upload_snapshot` | Put today's download in the locker, and never replace it |
| `upload_table` | Swap the old table for the new one |
| `query` | Count the permits in the locker without taking the file home |

### Lines worth knowing

```python
do = partial(_do, S3_STEPS if bucket else STEPS)
```
`partial` makes a shorter version of a function with one answer already filled in. Here: which list of steps we're doing.

```python
if bucket and report.passed:
    do("upload table", lambda: bucket.upload_table(data_dir))
```
Only a table that passed every check goes online. Otherwise, last week's good table stays there.

```python
# The manifest goes last. If it's in the bucket, then so is everything it lists.
```
If the internet stops halfway, there's no manifest, and the next run knows that it must upload again.

```python
partial.replace(path)
```
A download goes to a temporary name first. The real file is only replaced when the new one is complete. (Here `partial` is
just the name of that temporary file.)

```python
name = os.environ.get("AWS_BUCKET", "").strip()
```
Reads the bucket's name from an **environment variable**: a note that the terminal keeps for its programs. So the name is
never in the code, which is public.

### Where's the password?

There isn't one. `boto3`, Amazon's Python library, finds the pass that `aws login` left on your computer. At GitHub, it will
find the one-hour pass from OIDC. The code is the same for both.

📖 [boto3: S3](https://docs.aws.amazon.com/boto3/latest/guide/s3-uploading-files.html) ·
[DuckDB: reading from S3](https://duckdb.org/docs/current/core_extensions/httpfs/s3api)

## Step 11 · The weekly run

**Goal:** the data stays up to date without anyone typing a command. The whole step is one file,
`.github/workflows/weekly.yml`.

### What happens every Monday

1. GitHub starts a new, empty computer, and gets the code and the packages.
2. **Log in to AWS:** GitHub shows its badge, and AWS lends a pass for one hour.
3. **Run the pipeline:** the same command as on your own computer.
4. The report appears on the page of the run, and stays there as a download for 90 days.

### Lines worth knowing

```yaml
- cron: "23 13 * * 1"
```
Minute 23, hour 13, any day of the month, any month, on day 1 of the week (Monday). The time is in UTC. An odd minute is
less busy than a full hour, when many jobs start at once.

```yaml
id-token: write
```
The job may ask GitHub for its signed badge. In spite of the word "write", it can't change anything in the repository.

```yaml
if: ${{ !cancelled() }}
```
Normally, a failed step skips the ones after it. This one runs anyway, because a report about a problem is the most useful.

### If something goes wrong

GitHub emails you when a scheduled run fails. The bucket keeps the last good table. In a public repository, GitHub also
pauses the schedule after 60 days without any activity: open the **Actions** page and click **Enable workflow**.

📖 [Events: schedule](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)
