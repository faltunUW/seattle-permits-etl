# Troubleshooting

Every error hit in this project: symptom, layer, cause, fix and prevention. **Search this file first** (`Ctrl+F`).
Older ones are in [pyography's log](https://github.com/faltunUW/pyography/blob/main/docs/TROUBLESHOOTING.md).

## Index

| ID | Error text (search for this) | Layer | Step |
|---|---|---|---|
| [E-001](#e-001--ruff-e501-line-too-long) | `E501 Line too long` | ruff | 1 |
| [E-002](#e-002--ruff-w292-no-newline-at-end-of-file) | `W292 No newline at end of file` | ruff | 1 |
| [E-003](#e-003--pytest-permissionerror-on-its-temporary-folder) | `PermissionError: [WinError 5]` · `pytest-of-` | Windows / pytest | 3 |
| [E-004](#e-004--syntaxerror-invalid-syntax-while-collecting-tests) | `SyntaxError: invalid syntax` · `1 error during collection` | Python / pytest | 3 |
| [E-005](#e-005--no-module-named-pytest) | `No module named pytest` | terminal | 3 |
| [E-006](#e-006--syntaxerror-cannot-assign-to-function-call) | `SyntaxError: cannot assign to function call` | Python | 3 |
| [E-007](#e-007--extra-items-in-the-left-set) | `Extra items in the left set` · `Extra items in the right set` | the test | 5 |
| [E-008](#e-008--ruff-ruf007-prefer-itertoolspairwise) | `RUF007 Prefer itertools.pairwise()` | ruff | 8 |
| [E-009](#e-009--a-random-test-fails-with-no-files-found) | `No files found that match the pattern` · `.pytest_tmp` | pytest | 8 |
| [E-010](#e-010--aws-unknown-options) | `Unknown options: BlockPublicPolicy=true` | PowerShell | 10 |
| [E-011](#e-011--a-test-passes-alone-but-fails-together-with-the-others) | A test passes alone, but fails with the others | the tests | 10 |
| [E-012](#e-012--the-roles-id-is-visible-in-the-public-log) | `Authenticated as assumedRoleId` | GitHub Actions / AWS | 11 |

## How to follow a failing test to the bug

The message shows where the check failed, which is in the test. The bug is usually in the code the test calls.

**Try this first:** copy a strange name from the error, such as `flag_negative_days`, and search the whole project for it
(Ctrl+Shift+F in VS Code). Look at the results in `src`. The test file's name helps too: `test_spatial.py` checks
`spatial.py`.

If that doesn't find it, follow the calls:

1. **Read the test's name.** It says what should have happened.
2. **Read the first `E` line.** In `assert A == B`, A is what we got and B is what we wanted. What's different?
3. **Find which function gave A.** Look a few lines up in the test, then at its `import` lines for the file.
4. **Open that function** and ask which line decides the part that's wrong. If it calls another function, go there.

In VS Code, hold Ctrl and click a function's name to jump to it. `WALKTHROUGH.md` lists what each function does.

## Already known from pyography

- `Application Control policy has blocked this file`: use `uv run python -m <tool>` instead of the tool's `.exe`.
- `Failed to spawn` or `No pyproject.toml found`: the terminal is in the wrong folder.

---

## Errors

### E-001 · Ruff `E501 Line too long`
- **Date / who:** 2026-12-22 · Claude · Step 1
- **Symptom:** `E501 Line too long (103 > 100)` in `src/permits_etl/cli.py`.
- **Layer:** ruff. The code itself worked.
- **Cause:** one `print(...)` line was 3 characters over the project's 100-character limit.
- **Fix:** `uv run ruff format .` split it over several lines.
- **Prevent:** run `uv run ruff format .` before `uv run ruff check .`.

### E-002 · Ruff `W292 No newline at end of file`
- **Date / who:** 2026-12-22 · user, found by Claude · Step 1
- **Symptom:** `W292 No newline at end of file` in `tests/test_cli.py`. The tests still passed.
- **Layer:** ruff. The code itself worked.
- **Cause:** the pasted test ended on its last character, with no line break after it. Text files should end with
  one, and git shows `\ No newline at end of file` when it's missing.
- **Fix:** `uv run ruff format .`
- **Prevent:** run `uv run ruff format .` after pasting code, or turn on "Insert Final Newline" in VS Code.
- **Again:** 2026-12-29, step 10. This time it was already pushed, and it made the check at GitHub fail.

### E-003 · Pytest `PermissionError` on its temporary folder
- **Date / who:** 2026-12-22 · Claude · Step 3
- **Symptom:** every test that writes files stops with `PermissionError: [WinError 5] Access is denied` on a folder
  named `pytest-of-<your name>`.
- **Layer:** Windows. The tests and the code were fine.
- **Cause:** pytest keeps temporary files in a shared Windows folder. An old copy of that folder can't be opened by
  the normal account, probably because another program created it.
- **Fix:** `--basetemp=.pytest_tmp` in `pyproject.toml` gives this project its own folder, which git ignores.
- **Prevent:** already set for this project. Copy the setting into new projects on this computer.

### E-004 · `SyntaxError: invalid syntax` while collecting tests
- **Date / who:** 2026-12-22 · user · Step 3
- **Symptom:** `SyntaxError: invalid syntax` pointing at `assert first.folder ____ second.folder`, then
  `Interrupted: 1 error during collection`. No tests ran at all.
- **Layer:** Python. It couldn't read the test file, so pytest had nothing to run.
- **Cause:** a fill-in-the-blank `____` was still in the code. Python needs a real comparison there.
- **Fix:** replace every `____` with real code, save, and run again.
- **Prevent:** skip the long middle part of the message and read the last lines that start with `E`. They give the
  file, the line number, and `^^^^` under the exact spot.

### E-005 · `No module named pytest`
- **Date / who:** 2026-12-23 · user · Step 3
- **Symptom:** `uv run python -m pytest` stops with `python.exe: No module named pytest`. The path in the message shows
  a different Python (3.14) from the project's (3.13).
- **Layer:** the terminal. The code and the tests were fine.
- **Cause:** a new VS Code terminal had opened in the home folder. `uv` looks for `pyproject.toml` in the current
  folder and its parents. It found none, so it used a general Python that doesn't have pytest.
- **Fix:** `cd` into the project folder and run the command again.
- **Prevent:** check that the prompt ends with `02-seattle-permits-etl>` before running anything. In VS Code, open
  the project with File → Open Folder, and new terminals start in the right place.

### E-006 · `SyntaxError: cannot assign to function call`
- **Date / who:** 2026-12-23 · user · Step 3
- **Symptom:** `SyntaxError: cannot assign to function call here. Maybe you meant '==' instead of '='?` pointing at
  `if len(seen) = expected:`. No tests ran: `2 errors during collection`.
- **Layer:** Python. Both test files import the broken file, so both failed.
- **Cause:** a single `=` stores a value (`x = 5`). It can't ask a question, and an `if` needs a question.
- **Fix:** use a comparison. Here it's `!=` ("is different from").
- **Prevent:** `=` stores, `==` asks "same?", `!=` asks "different?". Python's "Maybe you meant" is only a guess: `==`
  would have run, but it would have raised the error on every good download.

### E-007 · `Extra items in the left set`
- **Date / who:** 2026-12-23 · user · Step 5
- **Symptom:** `AssertionError: assert {'flag_invalid_zip'} == {'add_flags:flag_invalid_zip '}`, then
  `Extra items in the left set` and `Extra items in the right set`.
- **Layer:** the test. The code gave the right answer.
- **Cause:** the expected name had two extras: the function's name in front (`add_flags:`) and a space at the end.
  Python compares text character by character, so even one space makes two names different.
- **Fix:** write only the mark's name between the quotes, exactly as the code spells it.
- **Prevent:** left is what we got, right is what the test expected. Compare the two, and look for spaces before the
  closing quote.

### E-008 · ruff `RUF007 Prefer itertools.pairwise()`
- **Date / who:** 2026-12-24 · Claude · Step 8
- **Symptom:** `RUF007 Prefer itertools.pairwise() over zip() when iterating over successive pairs` in `report.py`.
- **Layer:** ruff. The code worked.
- **Cause:** `zip(limits, limits[1:])` makes pairs of neighbors (1 and 2, 2 and 3, ...). Python has a clearer tool for it.
- **Fix:** `from itertools import pairwise`, then `pairwise(limits)`.
- **Prevent:** run `uv run ruff check .` after writing code. It often suggests the simpler way.

### E-009 · A random test fails with `No files found`
- **Date / who:** 2026-12-24 · user and Claude · Step 8
- **Symptom:** one test fails with `IO Error: No files found that match the pattern ".../.pytest_tmp/..."`. The next run
  passes, or a different test fails, although no code changed.
- **Layer:** pytest. The code and the test were fine.
- **Cause:** two test runs at the same time, one by the user and one by Claude. Both use the folder `.pytest_tmp`, and
  each run empties it when it starts. So the second run deleted files that the first one was still using. Proven by
  starting two runs together on purpose: both failed.
- **Fix:** wait until the other run is finished, and run the tests again.
- **Prevent:** one run at a time. A second one needs a folder of its own: `--basetemp=<another folder>`.

### E-010 · aws `Unknown options`
- **Date / who:** 2026-12-24 · Claude · Step 10, before the guide was used
- **Symptom:** `Unknown options: BlockPublicPolicy=true, RestrictPublicBuckets=true, ...` from `aws s3api`.
- **Layer:** PowerShell. The AWS command was right.
- **Cause:** in PowerShell, a comma makes a list. `a=true,b=true` was cut into separate pieces.
- **Fix:** put the whole value in double quotes: `"a=true,b=true"`.
- **Prevent:** quote every value that contains a comma. AWS's own examples are written for Linux, where it isn't needed.

### E-011 · A test passes alone, but fails together with the others
- **Date / who:** 2026-12-29 · Claude · Step 10
- **Symptom:** two tests in `test_storage.py` fail in the full run. With `-k` to run only those two, they pass.
- **Layer:** the tests. The code was fine.
- **Cause:** the pretend AWS (moto) remembers its files as long as pytest runs, so a test found files from an earlier one.
- **Fix:** empty it before every test, with a request to `/moto-api/reset`.
- **Prevent:** every test must start clean. If a test only fails in company, look for something that the tests share.

### E-012 · The role's ID is visible in the public log
- **Date / who:** 2026-12-29 · Claude · Step 11
- **Symptom:** the log of the first weekly run says `Authenticated as assumedRoleId AROA...`. The run itself was fine.
- **Layer:** the login step from AWS. `mask-aws-account-id` hides only the account number, not this ID.
- **Cause:** the step prints the ID on purpose. The account number can be worked out from it.
- **Fix:** save the ID as the secret `AWS_ROLE_ID`, and hide it with `::add-mask::` before the login step.
- **Prevent:** read the whole log of a new workflow once, as a stranger would.
