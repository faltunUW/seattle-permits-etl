# Troubleshooting

Every error hit in this project: symptom, layer, cause, fix and prevention. **Search this file first** (`Ctrl+F`).
Older ones are in [pyography's log](https://github.com/faltunUW/pyography/blob/main/docs/TROUBLESHOOTING.md).

## Index

| ID | Error text (search for this) | Layer | Step |
|---|---|---|---|
| [E-001](#e-001--ruff-e501-line-too-long) | `E501 Line too long` | ruff | 1 |
| [E-002](#e-002--ruff-w292-no-newline-at-end-of-file) | `W292 No newline at end of file` | ruff | 1 |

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
