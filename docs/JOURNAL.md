# Journal

A log of the build, step by step: what happened, the hands-on tasks, and reference quizzes with answers.

---

## 2026-12-20 to 2026-12-22 · Planning

- Settled 15 questions in four short rounds. Answers are in [`PLAN.md`](PLAN.md) §2, reasons in
  [`DECISIONS.md`](DECISIONS.md).
- Compared permits with four other live datasets before keeping them.

## 2026-12-22 · Step 1: Scaffold

**What was built:** an installable project with a `permits-etl` command, three tests, linting, and the docs.
The `run` command exists but stops with an error, because the pipeline isn't built yet.

**Study:** [`WALKTHROUGH.md` → Step 1](WALKTHROUGH.md#step-1--scaffold)

### Hands-on: Step 1

**A. Run it.** In the `02-seattle-permits-etl` folder:

```powershell
uv sync
uv run python -m pytest
uv run ruff check .
uv run python -m permits_etl run
```

Expected: 3 tests pass, ruff finds nothing, and the last command says the pipeline isn't built yet.

**B. Write one test** in `tests/test_cli.py`:

> Starting the program with no command at all should stop with exit code 2.

Hint: `test_version_option_prints_the_version` already shows how to catch `SystemExit` and read its code.
"No command" means passing an empty list to `main`.

> **Done 2026-12-22:** ran all the commands and added `test_no_command_stops_with_exit_code_2`, using code Claude
> explained line by line. Result: `4 passed`. Ruff then caught a missing line break at the end of the file (E-002).

### Reference quiz: Step 1

1. **What is an exit code, and why does `run` return 1 for now?**
   - It's the number a program hands back when it ends. 0 means success, anything else means failure.
   - GitHub Actions uses it to mark a job green or red. Returning 0 would report success for doing nothing.
2. **Why does `.gitignore` say `/data/` and not `data/`?**
   - `data/` ignores every folder with that name, including `tests/data/`. Tests would then pass on your computer
     and fail in CI because the files were never uploaded. The leading slash means "only at the top level".
3. **What is `__main__.py` for?**
   - Python runs it when you type `python -m permits_etl`. It avoids the generated `.exe` that Windows may block.
4. **Explain this line:** `def main(argv: Sequence[str] | None = None) -> int:`
   - `argv` is the list of words typed after the program name. `None` means "read them from the terminal".
   - Tests can pass their own list, such as `["run"]`, so they don't need a real terminal.
   - `-> int` says it returns the exit code.

---

## 2026-12-22 · Step 2: Source profile

**Prediction:** check that the permits are authentic by cross-checking them, and that the dataset is up to date.

**How it compared:** both were the right first questions. Authenticity: it's the city's official dataset, and US Census
housing counts show the same size and direction. Freshness: updated the same day. What the prediction left out: official
and up-to-date data can still contain mistakes, such as a $3.32 billion hookah lounge.

**What was built:** [`SOURCE.md`](SOURCE.md) and [`DATA_DICTIONARY.md`](DATA_DICTIONARY.md).

### Hands-on: Step 2

**A. Look at the raw data.** Open `data/preview/permits_odd_examples.csv` and `permits_newest_1000.csv`.

**B. Cross-check two permits.** Copy the `link` of two permits into a browser and compare the address and status.

**C. Find one odd thing** that `SOURCE.md` doesn't mention.

> **Done 2026-12-22:** both permits matched the portal. Two finds that `SOURCE.md` had missed: the portal lists **two
> addresses** for permit `6883542-DM` while the data has one, and that permit has **no zip code**. Checking further
> showed 9,280 permits with an address but no zip. The two-address problem can't be seen in the data at all; only
> comparing with another source revealed it.

### Reference quiz: Step 2

1. **Official data is still wrong sometimes. Why?**
   - People type it in. The city is a trustworthy source, but that doesn't make every value correct.
2. **Why compare with the Census if the data comes from the city?**
   - A check inside the same dataset can't catch a mistake that affects all of it. An independent source can.
3. **Why keep zip codes as text?**
   - They're labels, not amounts. As numbers, a code like 02139 would lose its leading zero.
4. **Why is an empty application date different from 1900-01-01?**
   - Empty honestly says "unknown". 1900-01-01 looks like a real date and would quietly break averages and charts.

---

## 2026-12-22 · Step 3: Extract

**Prediction:** skipped. The user asked a better question instead: why write code when the file can be downloaded by
hand? For a one-time look, it can. This pipeline runs every week with nobody there, so it needs code (D-16).

**What was built:** `permits-etl extract`, which saves a dated snapshot with a manifest, and 8 tests.

**Result:** 195,011 permits and 94 neighborhoods in 30 seconds, 19 MB compressed. Checked separately against totals the
city calculates: permits by class, type and status all match. A second run downloaded nothing.

### Hands-on: Step 3

**A. Run it yourself.** `uv run python -m permits_etl extract`, then open `manifest.json` in the new folder.

**B. Write one test** in `tests/test_extract.py`:

> Running on Monday and again on Tuesday should give two different folders, and Monday's should still exist.

**C. Bug hunt.** Claude breaks one line on this computer only; find it with the tests.

> **A and B done 2026-12-22:** added `test_a_new_day_gets_its_own_folder` from a fill-in-the-blank version. Result:
> `13 passed`. On the way, a leftover `____` gave a `SyntaxError` (E-004), which was good practice in reading only the
> lines that start with `E`. Also learned why `MONDAY` is in capitals (a shared constant) and `tuesday` isn't.
>
> **C done 2026-12-23:** the planted bug was `>` instead of `!=` in the final row count check. `>` only notices extra
> rows, so a download with a row missing (5 of 6) was accepted without an error. The test `_rows_missing` caught it.
> Fixed, `13 passed`. On the way: a terminal in the wrong folder (E-005) and `=` in place of a comparison (E-006).

### Reference quiz: Step 3

1. **How do we know the download is complete?**
   - The number of different permit numbers must equal the row count the city reports.
2. **What is idempotency, and where is it here?**
   - Doing something twice gives the same result as doing it once. A second run on the same day changes nothing.
3. **What is a checksum?**
   - A short fingerprint calculated from a file's contents. If one character changes, the fingerprint changes.
4. **Why use a pretend website in the tests?**
   - It's fast, works offline, and can misbehave on purpose. We can't ask the real city to send broken data.

---

## 2026-12-23 · Step 4: Stage

**Prediction (user):** "keep them and mark the problem", about permits dated 1900. This is the project's rule (Q4). The
keeping happens here; the marking happens in step 5.

**What was built:** `permits-etl stage`, which turns the newest snapshot into one Parquet table, and 22 test cases.

**Result:** 195,011 permits in, 195,011 out, in about 7 seconds. A separate script compared every cleaned value with the
raw file. Only 67 text values are written differently (66 cities and 1 state), and `N/A` became empty. Running it twice
gives exactly the same file.

**Found on the way:** 32 zip codes aren't 5 digits (such as `0`), and `location1` only repeats the coordinates (D-20).

### Hands-on: Step 4

**A. Run it yourself.** `uv run python -m permits_etl stage`

**B. Write one test** in `tests/test_stage.py`:

> When a permit's status changes from Issued to Completed, its fingerprint should be different.

**C. Bug hunt.** Claude breaks one line on this computer only; find it with the tests.

> **A and B done 2026-12-23:** added `test_a_new_status_gives_a_new_fingerprint` from a fill-in-the-blank version.
> Result: `36 passed`.
>
> **C done 2026-12-23, with help:** the planted bug was `folders[0]` (the oldest snapshot) instead of `folders[-1]` (the
> newest) in `latest_snapshot`. With only one snapshot on disk, running the program looked fine; only the test noticed.
> The hard part was getting from the failing test to the broken line. The method is now in `TROUBLESHOOTING.md`.

### Reference quiz: Step 4

1. **Why read everything as text first?**
   - So that we decide the types, not pandas. A guess can damage a value, such as a zip code.
2. **What is the fingerprint for?**
   - Step 6 compares this week's codes with last week's. Same code: skip. Different code: update.
3. **Why does an unreadable date stop the program?**
   - If it became empty, nobody would notice that something is wrong with the source.
4. **Why Parquet and not CSV?**
   - Parquet remembers the type of every column, and a program can read only the columns it needs. A CSV is only text.
5. **Explain this line:** `text = text.mask(text.isin(NO_VALUE))`
   - Wherever the value is `""` or `"N/A"`, replace it with a real "missing" value.

---

## 2026-12-23 · Step 5: Spatial

**Prediction:** skipped. The user asked what marking does, then approved all five extra marks (D-22).

**What was built:** `permits-etl spatial`, which adds map points, neighborhoods and nine yes/no flags, and 19 test cases.

**Result:** 195,011 permits in, 195,011 out, in about 4 seconds. 192,895 (99%) have a neighborhood, and every one of the
94 neighborhoods has permits. A separate script worked out every neighborhood with its own method and recounted the flags
from the raw text: no differences. No original value changed, and running it twice gives exactly the same file.

**Found on the way:** 953 permits are just outside the shapes, many of them houseboats and docks, so "outside Seattle land"
needed a distance (D-23). Our first count of negative days, 83, had looked at only one of five columns. It's 1,560.

### Hands-on: Step 5

**A. Run it yourself.** `uv run python -m permits_etl spatial`

**B. Write one test** in `tests/test_spatial.py`:

> A permit whose zip code is `0` should get the invalid zip mark, and no other mark.

**C. Bug hunt.** Claude breaks one line on this computer only; find it with the tests.

> **A and B done 2026-12-23:** added `test_a_zip_code_that_is_not_five_digits_is_marked` from a fill-in-the-blank version.
> Result: `56 passed`. On the way, two extras in the expected name made the test fail (E-007): the function's name in
> front, and a space at the end.
>
> **C done 2026-12-23, with help:** the planted bug was `<=` instead of `<` in `flag_negative_days`, so a permit with 0
> days was marked as negative. The hard part was again getting from the error to the right file. What worked: search the
> whole project for the strange name in the error. That is now the first tip in `TROUBLESHOOTING.md`.

### Reference quiz: Step 5

1. **What is a spatial join?**
   - Matching rows by place instead of by a shared ID: which shape is this point in?
2. **Why does longitude come before latitude in the code?**
   - Map software expects x (left-right) and then y (up-down). Swapped, Seattle's points would land off the map.
3. **Why can a join add rows, and how do we prevent it?**
   - If one point matches two shapes, it appears twice. We keep one match, then check that the permits are the same.
4. **Why isn't every permit without a neighborhood "outside Seattle land"?**
   - Most are houseboats and docks just past the edge of the shapes. Only 8 are really far away.
5. **Explain this line:** `"flag_issued_before_applied": permits["issued_date"] < permits["applied_date"]`
   - It compares the two dates in every row. The answer is yes when the permit was issued before anyone applied for it.

---

## 2026-12-23 · Step 6: Curate

**Prediction (user):** "cross check it to make sure there is no duplicate, also update the existing ones if there is a
change and add the new comings and save it as a new file. To make the crosscheck easier, I can use the fingerprint."

**How it compared:** this is how it works. Three details were added: vanished permits are kept and marked, the
neighborhood and flags are compared too, and the new file takes the old one's place.

**What was built:** `permits-etl curate`, which makes `data/curated/permits.parquet`, and 11 test cases.

**Result:** the first run added 195,011 permits in about a second. The second said `0 added, 0 updated, 0 deleted` and
left the file as it was. We have only one real snapshot, so a pretend next week was made from it: 2 new permits, 5
changed, 3 removed. The merge found exactly those, and no other permit changed.

### Hands-on: Step 6

**A. Run it yourself, twice.** `uv run python -m permits_etl curate`

**B. Write one test** in `tests/test_curate.py`:

> Week 1 has permit A. Week 2 has A and a new permit, B. The final table should have both, and 1 should count as added.

**C. Bug hunt.** Claude breaks one line on this computer only; find it with the tests.

> **A and B done 2026-12-23:** ran `curate`, and added `test_a_new_permit_is_added_next_to_the_old_one` from a
> fill-in-the-blank version, after asking what the blanks should be. Result: `68 passed`.
>
> **C done 2026-12-23:** the planted bug copied `last_changed` into `first_seen`, so a permit that came back seemed to
> be first seen a week late. Found by searching the project for `first_seen`, the name in the failing check.

### Reference quiz: Step 6

1. **What is an upsert?**
   - Update the records that exist, insert the ones that don't.
2. **Why isn't the fingerprint enough here?**
   - It's made before the neighborhood and flags. If our own rules change, the fingerprint stays the same.
3. **Why keep a permit that the city removed?**
   - Deleting it would hide that something changed. With the mark, everyone can choose to leave it out.
4. **Why refuse an older snapshot?**
   - It would replace newer values with old ones, and nobody would notice.
5. **Explain this line:** `vanished = old.index[~old.index.isin(new.index)]`
   - `~` means "not". It gives the permit numbers that are in the old table but not in the new snapshot.

## 2026-12-23 · Step 7: DuckDB and SQL checks

**Prediction (user):** check that the data comes from a trustworthy source, that it's up to date, and who has access to
it, so that nothing is broken or fake.

**How it compared:** "up to date" became a check of its own. "Nobody changed it" is covered by the checksums, which are
now checked again here. Access comes in the AWS steps. Added: four checks on the data itself, and one on the row count.

**What was built:** `permits-etl load`, which makes `data/permits.duckdb`, 6 SQL checks and 25 test cases.

**Result:** all 6 checks pass on 195,011 permits, in about 3 seconds. To see that they can also fail, copies of the real
data were spoiled on purpose: a lost permit, repeated permits, emptied dates, future dates, swapped map points, old data.
Each time, exactly the right check failed.

### Hands-on: Step 7

**A. Run it yourself.** `uv run python -m permits_etl load`

**B. Write one test** in `tests/test_load.py`:

> The city last updated the data a month ago. Only the "up to date" check should fail.

**C. Bug hunt.** Claude breaks one line on this computer only; find it with the tests.

> **A and B done 2026-12-24:** ran `load`, and added `test_old_data_is_found` from a fill-in-the-blank version.
> Result: `94 passed`.
>
> **C done 2026-12-24, step by step with hints:** the planted bug was `<` instead of `<>` in
> `row_count_matches_download.sql`, so the check noticed missing permits but not extra ones. Two things to remember: an
> `AssertionError` means the code ran but gave a different answer, and `!=` means the same as `<>` in DuckDB.

### Reference quiz: Step 7

1. **Why does a check select the wrong rows, and not the right ones?**
   - No rows means it passed. If it fails, the rows show where to look.
2. **What's the difference between `WHERE` and `HAVING`?**
   - `WHERE` filters rows. `HAVING` filters groups, after they're counted.
3. **Why doesn't a 1900 date fail the check?**
   - Step 5 already marked it. A check that always fails gets ignored.
4. **Why save the database if a check failed?**
   - To look for the reason. The run still ends as failed, so a scheduled job stops.
5. **Explain this line:** `HAVING count(*) > 1`
   - It keeps only the groups with more than one row. Grouped by permit number, those are the repeated permits.

## 2026-12-24 · Step 8: One command, quality report and map

**Prediction (user):** if a step fails, say what is wrong. Don't stop everything for one problem: let the other parts
finish, fix the problem, and then process it all together.

**How it compared:** right for the checks, which don't need each other. All of them run, and the report is still made.
The steps do need each other, so a failed step stops the run. Finished work is kept, and running again continues.

**What was built:** `permits-etl run`, a quality report, a map, and 15 test cases.

**Result:** the first real update. On a copy of the data, `run` downloaded a second snapshot and finished in 43 seconds:

| | Permits |
|---|---|
| New | 26 |
| Updated | 17,183 |
| Removed | 0 |

**Why so many updates in one day?** It looked wrong, so the two downloads were compared column by column. The merge was
right: the city had changed its review-day counts on about 17,000 permits. Only 234 permits had a new status. The city's
change also fixed most negative day counts, from 1,560 permits to 109.

### Hands-on: Step 8

**A. Run it yourself.** `uv run python -m permits_etl run`, then open `data/report/quality_report.md`.

**B. Write one test** in `tests/test_run.py`:

> There's no internet. The error should name the step that failed: the first one, extract.

**C. Bug hunt.** Claude breaks one line on this computer only; find it with the tests.

> **A and B done 2026-12-24:** the first real update in the final table: 26 new and 17,183 updated permits, and every
> check passed. Added `test_no_internet_names_the_download_step` from a fill-in-the-blank version. Result: `109 passed`.
>
> **C done 2026-12-24:** the planted bug was `STEPS[number - 1:]` instead of `STEPS[number:]`, an off-by-one error. The
> message listed `stage` as "not run", although it ran and failed. Two test runs at the same time also caused a
> confusing failure that had nothing to do with the code (E-009).

### Reference quiz: Step 8

1. **Why does a failed step stop the run, but a failed check doesn't?**
   - The next step needs the file. The checks don't need each other.
2. **What would happen if `curate` ran after `stage` failed?**
   - It would use last week's file, and old data would look new.
3. **Why does the map show permits per square mile?**
   - Large neighborhoods have more permits just because they're large.
4. **Why were 17,183 updates checked by hand?**
   - A surprising number is either a mistake or news. Here it was news: the city recalculated its day counts.
5. **Explain this line:** `if skipped := STEPS[number:]:`
   - `:=` stores a value and tests it at once. If any steps are left after this one, they're listed as "Not run".

## 2026-12-24 · Step 9: CI on GitHub Actions

**Prediction (user):** skipped.

**What was built:** `.github/workflows/ci.yml`, and a badge in the README that shows whether the last check passed.

**Result:** passed on the first run, in about one minute. All 109 tests ran on each computer:

| Computer | Python | Tests took |
|---|---|---|
| Linux | 3.12 | 23 seconds |
| Linux | 3.13 | 14 seconds |
| Windows | 3.13 | 28 seconds |

### Hands-on: Step 9

**A. Look at a real run.** Open the Actions page of the repository, and find the step that ran the tests.

**B. Write one test** in `tests/test_cli.py`:

> Asking for help should succeed, and the help text should mention the `run` command.

**C. Bug hunt.** Claude breaks one line on this computer only; find it with the tests.

> **A and B done 2026-12-24:** looked at a real run, and asked where the three computers come from (GitHub lends them,
> and deletes them after each run). Added `test_help_mentions_the_run_command` from a fill-in-the-blank version.
> Result: `110 passed`.
>
> **C done 2026-12-24, with a hint:** the planted bug was `return 0` instead of `return 0 if report.passed else 1` at the
> end of `cli.py`. The program printed "PROBLEMS FOUND" but ended with the code for success, and GitHub only looks at
> the code. The first guess was the correct line in `load`; the broken one was in `run`, further down.

### Reference quiz: Step 9

1. **Why test on another computer?**
   - To find things that only work on ours: a file that wasn't committed, a missing package, or Windows-only code.
2. **How does GitHub know that a step failed?**
   - By its exit code. 0 is success, and anything else is failure.
3. **Why may the job only read?**
   - It doesn't need more. If something goes wrong, it can't do much harm.
4. **Why use the long code and not `v7`?**
   - The long code always means the same version. A name can later point to different code.
5. **Explain this line:** `fail-fast: false`
   - If one computer fails, the others still finish, so we see every problem at once.

## 2026-12-24 to 2026-12-29 · Step 10: AWS storage and keyless login

**Prediction (user):** skipped, to finish the project on 2026-12-29.

**What was built:** [`AWS_SETUP.md`](AWS_SETUP.md), the rule files in `aws/`, `storage.py`, `run --target s3`, the `cloud`
command, and a [flow chart of the whole system](pipeline.md). The AWS commands were tried against a pretend AWS (moto)
first. That found one mistake before the user could hit it (E-010).

**The real account, done by the user on 2026-12-29:** two-step login, two spending alarms, the AWS program, `aws login`, the
private bucket with its 90-day rule, GitHub's identity provider and role, and two secrets at GitHub.

**Result:** `120 passed` on GitHub's three computers. The first runs with the real bucket
worked too: 195,088 permits.

### Hands-on: Step 10

**A. Run it with the real bucket**, then ask the bucket how many permits it has.

**B. Write one test** in `tests/test_cli.py`:

> `run --target s3` without a bucket name should end with exit code 1, and the error should mention `AWS_BUCKET`.

**C. Bug hunt.** Claude breaks one line of `storage.py` in a practice copy; find it with the tests.

> **A done 2026-12-29:** ran it twice with the real bucket. The second run found today's snapshot already there, and changed
> nothing: 195,088 permits both times, and every check passed. `cloud` counted the same number inside the bucket.
>
> **B done 2026-12-29:** added `test_s3_without_a_bucket_name_gives_a_clear_error` from a fill-in-the-blank version. Result:
> `121 passed`. GitHub's check then failed because of a missing line break at the end of the file (E-002 again).
>
> **C done 2026-12-29, with step-by-step help:** the planted bug was `!=` instead of `==` in `_has`. The code found the right
> file in the bucket, but said "that's not it", so nothing was downloaded.

### Reference quiz: Step 10

1. **Why does the pipeline need a bucket at all?**
   - GitHub's computers are empty at every start. Without last week's table, every permit would look new.
2. **Why is the manifest uploaded last?**
   - It works like a "finished" stamp. If the upload stops halfway, the stamp is missing, and the next run tries again.
3. **What happens in the bucket when a check fails?**
   - The new download is saved, but the final table stays as it was. Readers never get a table with known problems.
4. **How does GitHub get in without a password?**
   - It shows a signed badge (OIDC). AWS checks that it's from the `main` branch of this repository, and lends a one-hour
     pass that can't delete anything.
5. **Explain this line:** `if bucket and report.passed:`
   - Both must be true: we're using a bucket, and every check passed. With `run --target local`, `bucket` is `None`, which
     counts as false.

## 2026-12-29 · Step 11: Weekly run

**What was built:** `.github/workflows/weekly.yml`. It logs in without a password, runs the pipeline, and keeps the report.

### Hands-on: Step 11

**A. Start it once by hand:** Actions → **Weekly run** → **Run workflow**. Then open the run and read the report.

> **A done 2026-12-29:** passed on the first run, in 38 seconds. It got the table from the bucket, all 195,088 permits went
> through every step, every check passed, and the table was saved again. The log showed the role's ID, which is now hidden
> (E-012).

### Reference quiz: Step 11

1. **Why start it by hand if it runs every week?**
   - To see today that it works, instead of finding a mistake next Monday.
2. **How does the job know which permits are new?**
   - It starts by getting last week's table from the bucket.
3. **Why does the report appear even when a check fails?**
   - That's when we need it. `!cancelled()` runs the step after a failure too.
4. **Why may only one run at a time change the bucket?**
   - Both would start from the same old table, and the slower one would overwrite the other's work.
5. **Explain this line:** `role-to-assume: ${{ secrets.AWS_ROLE_ARN }}`
   - It says which role (which set of permissions) the job asks AWS for. The name comes from GitHub's secrets, so it's
     hidden in the public logs.

## 2026-12-29 · Step 12: Wrap-up

**What was built:** the final README, the [flow chart](pipeline.md), and a check of the whole project against
[`PLAN.md`](PLAN.md) §6. The interview notes are private and aren't on GitHub.

**Result:** the second weekly run passed too, and its log shows `***` in place of the role's ID. The old log was deleted.
All 12 steps are done.

### Reference quiz: the whole project

1. **What does the pipeline do, in one sentence?**
   - Every week, it downloads Seattle's building permits, cleans and maps them, checks them, and keeps the result in AWS.
2. **What does "idempotent" mean, and how do we know that ours is?**
   - Running it again changes nothing. A test proves it, and so did the four runs on 2026-12-29: 195,088 permits each time.
3. **Why mark bad data and not delete it?**
   - Everyone can decide for themselves, and no permit disappears without a trace.
4. **What's the weakest point?**
   - The city's website. If it changes its columns, the run stops with a clear message, and the last good table stays.
