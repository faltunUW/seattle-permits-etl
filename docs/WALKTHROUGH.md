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
