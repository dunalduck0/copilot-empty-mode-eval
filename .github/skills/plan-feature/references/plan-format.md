# Plan format (every plan)

A plan is one file: `docs/exec-plans/active/YYYY-MM-DD-<slug>.md`. A full plan uses the skeleton in `full-plan.md`. A lightweight plan uses the template at the end of this file. Both use the rules and blocks below. Replace `<...>`; delete sections that do not apply.

## Task rules

- Every task uses the task card below, with every field filled.
- **Owns** = exact files, or a directory the task owns exclusively. No overlap between tasks in the same wave; test files named in Acceptance checks count as owned. Shared files (route registries, DI wiring, index exports, migrations) belong to one task or to the integration task. A UI task owns the journey file for each path it adds.
- No file owned by another active plan, unless the task is sequenced after that plan and says so.
- Size (*default*): one task ≤ ~5 files and one domain or layer group.
- The gate stays green after every task.
- A wave starts when its dependencies are complete on the base branch. Serial same-branch work needs no per-task merge. If task branches are explicitly selected, their integration follows the plan's merge approval gates; concurrent tasks require genuine shared coordination and isolated worktrees, otherwise serialize.
- A lint or check task: its failure message states the rule, the fix, and the doc to read; its Acceptance checks include a violating fixture that makes the check fail.
- Operations that are destructive or irreversible outside an isolated environment (deploys, changes to real data) are never tasks. List them under Human-only steps. The merge of the base branch into the default branch is listed there too, unless `AGENTS.md` allows agents to do it.

## Writing rules

Remove guesswork without dictating internals.

- Exact names for everything visible outside the task: owned paths, public functions, contract fields, error codes, env vars, CLI flags, test names.
- Every value stated: limits, defaults, timeouts, page sizes, user-facing messages.
- Test cases listed by name with the expected result.
- UI: components, states (loading, empty, error, success), copy text, placement.
- Banned in tasks: "TBD", "e.g.", "as appropriate", "if needed", "something like", "etc.".

## Blocks

Each block includes its heading. Where a skeleton shows a heading followed by `<Block above.>` or `<Block from plan-format.md.>`, replace both with the block.

### Context for implementers

```markdown
## Context for implementers
- Follow the `implement-plan` skill. Read first: `AGENTS.md`, `ARCHITECTURE.md`, `docs/design-docs/core-beliefs.md`, <other docs>.
- Do NOT ask the user. Follow the plan as written; when something is wrong or missing, log `BLOCKER:` or `DECISION:` in the Progress log and continue (rules: `implement-plan` section 2).
- Base branch: `<branch>`. Follow `AGENTS.md` and reuse the branch assigned to the worktree; do not create, switch, or rename branches, or address a missing branch except through an authorized action. State whether tasks run serially on that branch or use explicitly selected task branches. A local `STARTED` line is not an atomic claim. Pushes and pull-request creation require explicit authorization. Every merge requires human review and explicit approval of the exact revision, authorization, required checks, and platform permission.
- Before starting, confirm dependencies have `DONE` entries on the assigned base branch and append `STARTED` locally. For concurrent work, use genuine shared coordination that assigns exclusive ownership and isolated worktrees; if unavailable, serialize or report a blocker.
- Review: self-review, plus one reviewer agent with fresh context (give it the diff, the task card, and `core-beliefs.md`) when you can start one. <Other reviewers and how to request them.>
- Gate command: `<cmd>`. Known-red before this plan: `<cmd → failing checks>` | none.
- Install: `<cmd>`. Run in isolation: `<cmd>` (env: `<PORT, DATA_DIR>`) | not available. Stop and clean up: `<cmd>`.
- A command that this plan creates exists only after the task that creates it (`<T-0X>`); until then, skip the steps that need it.
- Evidence dir: `<path>/<T-ID>/` (committed | attached to the pull request).
- Patterns to follow: `<paths>`. Patterns NOT to copy: `<path>` (TD-###).
- Human-only steps are listed below. Never run them.
```

### Task card

```markdown
### T-0X: <imperative title>
- **Type:** feature | fix | diagnosis | harness | docs | integration
- **Wave:** <n>   **Depends on:** <T-IDs | none>
- **Goal:** <one sentence>
- **Owns:** `<file or directory/>`, ... (exclusive within the wave; nothing else, apart from what `implement-plan` section 0 always allows)
- **Contracts:** uses <name>; provides <name> (Design › Contracts)
- **Covers:** AC-1, NF-2 | Harness: <item> | Docs: <file>
- **Acceptance checks:**
  - Tests to add: `<test file>` — `<test name>` → <expected>
  - Commands that MUST pass: `<cmd>` → <expected>
  - E2E (if any): <exact steps → expected result>
- **Done when:**
  - <objective condition>
  - the gate command passes
  - present on the base branch with the `DONE` line in the Progress log; if a task branch is explicitly used, its merge has the required approval
- **Notes:** follow `<pattern file>`; do not copy `<path>` (TD-###).
```

### Human-only steps

```markdown
## Human-only steps
Pushing and pull-request creation require explicit authorization; list them here when not authorized.
| Step | When | Exact command or action | Check first | Rollback |
|---|---|---|---|---|
| Review and explicitly approve merge of `<base branch>` at its final revision | after the last task | review Outcome, evidence, and exact revision; explicitly approve it | required checks and changes | withdraw approval before merge |
```

### Decision log

```markdown
## Decision log
| Date | Decision | Alternatives | Reason |
|---|---|---|---|
```

### Progress log

```markdown
## Progress log (append-only, one line per entry)
- <date> T-0X STARTED — <branch>
- <date> T-0X DONE — gate: pass | known-red only — tests: <names> — evidence: <path> — notes: <...>
- <date> T-0X BLOCKER: <what, where, needed change>
- <date> T-0X DECISION: <choice> — <reason>
- <date> T-0X ROOT CAUSE: `<file>:<function>` — <faulty logic> — evidence: <...>   (diagnosis tasks only)
- <date> PLANNER RESOLVED (T-0X, <entry date>): <change made>; redo: <T-IDs | none>
```

## Lightweight plan template

```markdown
# Plan (lightweight): <title>

Status: active   Created: <date>

## Context for implementers
<Block above.>

## Change
<What and why, 2–4 lines.>

## Acceptance criteria
- AC-1: Given <context>, when <action>, then <observable result>.

## Fix details (fixes only)
<Template in fixes.md.>

## Task
<One task card. Type: feature | fix | harness | docs. Wave and Depends on: none. Its last Done-when lines: Outcome written; plan moved to `docs/exec-plans/completed/`.>

## Human-only steps
<Block above.>

## Decision log
<Block above.>

## Progress log (append-only, one line per entry)
<Block above.>

## Outcome (the task fills this, then moves the plan to `completed/`)
```
