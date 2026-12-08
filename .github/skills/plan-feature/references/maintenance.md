# Maintenance runs — doc gardening and garbage collection

Run when asked, or on the cadence in `docs/PLANS.md` (*default*: weekly). Purpose: pay debt down continuously in small pieces, and remove bad patterns before agents copy them. Do P1 and P2 first, then M1–M4 in place of P3 and P5. P4, P6 (the items that apply), and P7 still apply to each plan written in M2 or M3.

Inputs: `core-beliefs.md`, `ARCHITECTURE.md`, open `TD-###` entries, unresolved `harness suggestion` and `harness gap` entries in the Progress logs of completed plans, human review comments and human-authored changes merged since the last run, `QUALITY_SCORE.md`.

## M1. Doc gardening (you fix these yourself)

- Compare `AGENTS.md`, `ARCHITECTURE.md`, and every file under `docs/` with the code and commands as they are now.
- Fix docs that are stale, wrong, unlinked, or missing from an index. Update the `Last verified` date of each doc you checked.
- What the code actually does is the fact. If that behaviour is a bug, do not edit the doc to match it: log `TD-###` or plan a fix.

## M2. Garbage collection (you plan, implementers fix)

- First, one plan per open missing-gate `TD-###`, in this order: gate command, isolated boot, architecture lint, doc lint.
- Then search the code for: deviations from each core belief; layering violations and lint suppressions; duplicated helpers; untyped external data; oversized files; copies of patterns listed as debt.
- Prioritise patterns that appear in more than one place.
- One lightweight plan per finding (`plan-format.md`): one task, no behaviour change, small enough to review in about a minute.

## M3. Promote rules into code

- A deviation found in two or more places, or a documented rule broken again, gets a task that adds a lint or structural test with a remediation message. Sequence it after the plans that remove the existing violations.
- A `harness gap` entry becomes a harness task, or a doc line when the gap is missing information. A `harness suggestion` becomes a doc line, or a lint task when it can be mechanised. Append `PLANNER RESOLVED` to that plan's Progress log for each entry handled.

## M4. Regrade and report

- Update `QUALITY_SCORE.md` (grades and `Last verified`) for every domain and layer scanned. Close paid `TD-###` entries; add new ones.
- Commit the M1–M4 doc edits on the branch assigned to the worktree after required checks. Do not create or switch branches. Push or create a pull request only with explicit authorization; report either as a remaining action when unauthorized. Any merge requires human review and explicit approval of the exact revision.
- Message to the user: docs fixed, plans written, grade changes, debt opened and closed.
