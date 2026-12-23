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
