# Project 02 — Automated Geospatial ETL Pipeline (Seattle Building Permits)

This folder is Project 2 of the user's 12-project geospatial and AI industry portfolio. Read `docs/PLAN.md` first. It holds every settled decision.

## Working rules (set by the user; carried from Project 1)

- **The user is in charge.** Their commands overrule everything, including skills and Claude's recommendations.
- **One project at a time.** Work only on Project 2 here. Don't plan or ask about other projects. Move on only when the user says so.
- **Learning mode.** Claude writes the main code; the user studies it to learn. Build one step at a time and let the user study each step before continuing.
- **Hands-on loop.** Every build step follows `docs/PLAN.md` §5:
  - The user predicts the approach first.
  - The user writes some of the tests from English descriptions.
  - The user runs `uv run python -m pytest` and `uv run ruff check .` in their own terminal.
  - The user finds one planted bug.
  - Claude writes a reference quiz *with key-point answers* into `docs/JOURNAL.md`, including one "explain this line" question.
  - **Never ask the user quiz questions.** They read the answers when they want to.
  - Keep the pace brisk.
  - Don't run the user's hands-on commands for them, and don't write the tests they're assigned.
- **Explain before instructing.** Whenever the user is asked to run a command or do a task, use this fixed layout:
  - **🎯 Goal:** one line: "We're doing X so that Y."
  - **📍 Where we are:** one line, e.g. "Step 3 › Extract", followed by the progress bar copied from the README.
  - **🪜 Steps:** numbered, one action each.
  - **📖 Terms:** what each command, flag, keyword or term is for.
  - **✅ Done when:** the expected result, plus what to reply.

  Keep it short and well structured, with no walls of text. Never just give orders.
- **Describe the work (set 2026-12-29).** Explain what we're doing, the code and each step in plain words, so the user can
  understand it. Keep the flow chart in `docs/pipeline.md` up to date.
- **Progress bar.** `README.md` → "Build progress" is the single source of percent complete.
  - There are 12 equal steps of about 8.3% each.
  - Partial credit inside a step: build ~60%, user's tests ~20%, bug hunt ~20%.
  - Update it whenever part of a step finishes, and commit it with that work.
  - The bar is 20 characters: one `█` per 5%, rounded down, then `░`.
- **Ask in small rounds.** Don't dump every open question at once.
- **Error log.** Every error or confusing message hit in this project, by the user or by Claude, gets an entry in `docs/TROUBLESHOOTING.md` (symptom, layer, cause, fix, prevention), plus an index row. When an error appears, search that file first.
- **Document as you go.** Keep `docs/DECISIONS.md` and `docs/JOURNAL.md` current so the process can be pushed to GitHub and reused for job interviews.
- **Interview notes are private.** They go in `private/`, which git ignores, never in `docs/`.
- **Protect personal information (set 2026-12-22): "no matter what".** This repo is public. Before **every** push, scan the files and the commits being pushed for emails, passwords, keys, tokens, phone numbers, AWS account IDs and paths containing a user name. If anything is found, stop and don't push. Commits use the GitHub noreply email. Only the author name (license, package details, commits) is public.
- Before the first push, confirm `gh auth status` shows the user logged in.

## AWS safety rules (this project)

- **The user does these themselves:**
  - create the AWS account and enter payment details
  - sign in to the console
  - turn on MFA
  - set up the budget alert

  Claude never handles AWS passwords, access keys or payment details. Claude writes the commands and policies, and explains them.
- Never create or use **root access keys**. Never commit any AWS credential. CI uses **OIDC only**.
- The bucket stays **private**: Block Public Access is on. IAM policies are least-privilege and scoped to one bucket and one repo.
- Every AWS step must keep `--target local` working with no AWS at all.
- Before any command that creates or changes AWS resources, state what it creates and what it could cost.

## First thing to do in a new chat

If `private/HANDOFF.md` exists, read it first. It says where the last chat stopped. It's only on the user's computer.

Planning is complete (all 15 questions settled 2026-12-22). Read the latest entry in `docs/JOURNAL.md` to see which build step is current. If the user's hands-on tasks for that step aren't done, help them finish those first. Build the next step only when the user says "next".

## Shared references

- Original brief: `../00-geoai-portfolio/Industry_Portfolio_12_Projects_Learning_Order.pdf` (page 2)
- Verified data sources for all projects: `../00-geoai-portfolio/data-sources-verified-2026-11-23.md`
- Project 1, for patterns such as the docs layout, TROUBLESHOOTING format and README progress bar: `../01-pyography/`
