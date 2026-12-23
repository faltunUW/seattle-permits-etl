# Troubleshooting

Every error hit in this project: symptom, layer, cause, fix and prevention. **Search this file first** (`Ctrl+F`).
Older ones are in [pyography's log](https://github.com/faltunUW/pyography/blob/main/docs/TROUBLESHOOTING.md).

## Index

| ID | Error text (search for this) | Layer | Step |
|---|---|---|---|
| [E-001](#e-001--ruff-e501-line-too-long) | `E501 Line too long` | ruff | 1 |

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
