# Plan format

The plan is one file: `docs/exec-plans/active/YYYY-MM-DD-bootstrap-<slug>.md`, built from the Plan skeleton below. Replace `<...>`; delete sections that do not apply.

## Task rules

- Every task uses the task card below, with every field filled.
- **Owns** = exact files, or a directory the task owns exclusively. No overlap between tasks in the same wave; test files named in Acceptance checks count as owned. Shared wiring files belong to one task or to the integration task. A UI task owns the journey file for each path it adds.
- Size (*default*): one task ≤ ~5 files and one domain or layer group. The scaffold task may exceed this.
- A wave starts only when the previous wave's completed work is present on the base branch; serial same-branch work needs no per-task merge. If task branches are explicitly selected, their integration follows the plan's merge approval gates. The gate stays green after every task. The dependency graph is acyclic.
- A lint or check task: its failure message states the rule, the fix, and the doc to read; its Acceptance checks include a violating fixture that makes the check fail.
- Operations that are destructive or irreversible outside an isolated environment (deploys, changes to real data) are never tasks. List them under Human-only steps. Every merge requires human review and explicit approval of its exact revision; list approval separately from each merge action, including task-branch and plan-only merges when used. The default actor for merging into the default branch is the planner agent after approval, subject to authorization, required checks, and platform permissions. If human-only merging was chosen, list that action as human-only too.
- If secrets are required, specify the private human entry and update flow, storage, permissions, loading, and a verification that does not expose values. Assign implementation and verification of the setup flow to tasks; never put actual secrets in the plan. Otherwise state that no secret setup is required.
- Produce a wave table and a traceability table (AC/NF → tasks → verification).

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
- Read first: `AGENTS.md`, `ARCHITECTURE.md`, `docs/design-docs/core-beliefs.md`, <other docs>. Use the required `implement-plan` skill; if it is unavailable, stop and report the prerequisite. It must not override the plan's merge approval or permission rules.
- Do NOT ask the user. Follow the plan as written; log `BLOCKER:` for missing requirements or failed prerequisites and stop affected work. Record safe, in-scope choices as `DECISION:` in the Progress log.
- Base branch: `<branch>`. Reuse the branch assigned to the worktree. Branch workflow: <serial same-branch or explicitly selected task-branch workflow, plus merge actor and approval gates>. Do not create, switch, or rename branches; address a missing or incorrect branch only through an authorized action. Serial same-branch work needs no task branch, claim push, rebase, or task merge. Any push or pull-request creation requires explicit user authorization. Every merge requires human review and explicit approval of the exact revision, authorization, required checks, and platform permission.
- Before starting, confirm dependencies have `DONE` entries on the assigned base branch and append `STARTED` locally. A local progress entry is not an atomic claim: concurrent tasks require genuine shared coordination and isolated worktrees; otherwise serialize or report a blocker. Work only in owned paths and the plan's Progress log. Run the task's acceptance checks and gate, review the diff, and record evidence and `DONE`. For an explicitly selected task branch, follow the plan's authorized merge gates; for serial same-branch work, no task merge is needed. On a failure or blocked action, record `BLOCKER:` instead of claiming completion.
- Review: self-review, plus one reviewer agent with fresh context (give it the diff, the task card, and `core-beliefs.md`) when you can start one. <Other reviewers and how to request them.>
- Gate command: `<cmd>`. Known-red before this plan: `<cmd → failing checks>` | none.
- Install: `<cmd>`. Run in isolation: `<cmd>` (env: `<PORT, DATA_DIR>`) | not available. Stop and clean up: `<cmd>`.
- A command that this plan creates exists only after the task that creates it (`<T-0X>`); until then, skip the steps that need it.
- Evidence dir: `<path>/<T-ID>/` (committed | attached to the pull request).
- Patterns to follow: `<paths>`. Patterns NOT to copy: `<path>` (TD-###).
- Human-only steps are listed below. Never run them. The planner agent may merge the completed base branch into the default branch only under the approval and permission policy in `AGENTS.md`.
```

### Task card

```markdown
### T-0X: <imperative title>
- **Type:** feature | fix | diagnosis | harness | docs | integration
- **Wave:** <n>   **Depends on:** <T-IDs | none>
- **Goal:** <one sentence>
- **Owns:** `<file or directory/>`, ... (exclusive within the wave; the Progress log may also be updated)
- **Contracts:** uses <name>; provides <name> (Design › Contracts)
- **Covers:** AC-1, NF-2 | Harness: <item> | Docs: <file>
- **Acceptance checks:**
  - Tests to add: `<test file>` — `<test name>` → <expected>
  - Commands that MUST pass: `<cmd>` → <expected>
  - E2E (if any): <exact steps → expected result>
- **Done when:**
  - <objective condition>
  - the gate command passes
  - present on the base branch, with the `DONE` line in the Progress log; if a task branch is explicitly used, its merge has the required approval
- **Notes:** follow `<pattern file>`; do not copy `<path>` (TD-###).
```

### Human-only steps

Replace the example rows and merge paragraph with the chosen policy. Add an approval row for every task-branch or plan-only merge when used; plan-only approval does not approve later merges. Pushing and pull-request creation also require explicit authorization; list these as human-only steps when not authorized. Omit secret entry when no secret is required, and include a human merge row only for a human-only merge policy.

```markdown
## Human-only steps
| Step | When | Exact command or action | Check first | Rollback |
|---|---|---|---|---|
| Review and explicitly approve merge of `<base branch>` at its final revision | after the last task | review outcome, evidence, and revision; explicitly approve that revision | required checks and changes | withdraw approval before merge |
| <Private secret entry, only when required; or human merge if that policy was chosen> | <when> | <safe action> | <check> | <rollback> |

Default after approval: the planner agent merges the approved revision into `<default branch>` only when separately authorized and allowed by platform permissions and branch protection. A pull request or passing checks do not constitute approval. If the revision changes, obtain fresh approval. Otherwise report the blocker; do not merge.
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

## Spec template — `docs/product-specs/<slug>.md`

```markdown
# <Product / first feature>

Status: accepted   Plan: `docs/exec-plans/active/<plan>.md`

## Problem
## Users
## Behaviour
## Acceptance criteria
- AC-1: Given <context>, when <action>, then <observable result>.
- AC-2: Given <invalid input>, when <action>, then <error behaviour, status or message>.
## Non-functional criteria
- NF-1: <metric with a number>.
## Assumptions
- <assumption> (default, because <reason>)
## Out of scope
## Open questions
- (none) — must be empty before handoff
```

## Plan skeleton

```markdown
# Plan: Bootstrap <product>

Status: active   Created: <date>   Spec: `docs/product-specs/<slug>.md`

## Context for implementers
<Block above.>

## Stack
| Concern | Choice | Version | Config path |
|---|---|---|---|
| Language / runtime | | | |
| Framework | | | |
| Package manager | | | |
| Formatter | | | |
| Linter | | | |
| Type checker | | | |
| Test runner / coverage | | | |
| Boundary parser | | | |
| Logger | | | |
| Metrics / traces | | | |
| Architecture lint | | | |
| CI | | | |
| UI automation (UI only) | | | |
| Evaluation (if required) | | | |

## Command targets
| Target | Runs |
|---|---|
| setup | |
| dev | |
| stop | |
| health | |
| build | |
| format | |
| lint | |
| typecheck | |
| test | |
| test:integration | |
| seed | |
| logs | |
| docs | |
| ui:snapshot (UI only) | |
| workload (if budgets) | |
| eval (if required) | |
| check | every script in `<gates dir>`: format check, lint, typecheck, architecture lint, doc lint, test, test:integration |

## Design
### Contracts
<Exact types, schemas, signatures, errors, and DB schema, in the target language.>
### Boundary parsing
| Entry point | Source | Schema |
|---|---|---|
### Data flow
- <path>: <entry> → <layers> → <store>

## Waves
| Wave | Tasks (concurrent only with shared coordination) |
|---|---|
| 0a | T-01 (scaffold: app skeleton, package manager, every tool in the Stack table, command-target file, formatter, linter, type checker, test runner) |
| 0b | T-02 (architecture and taste lints), T-03 (isolated boot, stop, health, logs, seed), T-04 (generated docs, dependency references) |
| 0c | T-05 (CI, maintenance trigger), T-06 (metrics, traces, workload: if required), T-07 (UI observability: if UI) |
| 0d | T-08 (doc lint) |
| 1 | T-09 (contracts) |
| 2 | T-10 … (feature tasks) |
| N | T-NN (integration & verification) |

Dependencies: <list>

## Tasks
<Task cards. The last one is the integration task.>

## Traceability
| AC / NF / harness row | Tasks | Verified by |
|---|---|---|

## Human-only steps
<Block above.>

## Risks & rollback
| Risk | Mitigation | Rollback |
|---|---|---|

## Decision log
<Block above.>

## Progress log (append-only, one line per entry)
<Block above.>

## Outcome (the integration task fills this, then moves the plan to `completed/`)
```

## Integration task (last wave)

```markdown
### T-NN: Integration & verification
- **Type:** integration
- **Wave:** <last>   **Depends on:** all other tasks
- **Goal:** Prove the whole plan works together and close it.
- **Owns:** shared wiring `<paths>`, `README.md`, `docs/QUALITY_SCORE.md`, `docs/generated/`, this plan file, the spec's `Plan:` line and its row in `docs/product-specs/index.md`
- **Covers:** every AC and NF
- **Acceptance checks:**
  - Fresh clone → `<setup cmd>` → `<check cmd>` passes.
  - Two instances boot at the same time on different ports and data dirs; both health checks pass; `<stop cmd>` removes both.
  - Each AC exercised end to end; evidence saved under the evidence dir.
  - Each NF measured with `<cmd or query>`.
  - Every command in `AGENTS.md` works as written.
- **Done when:** all of the above verified; quality grades set; Outcome written; plan moved to `docs/exec-plans/completed/`; the spec's `Plan:` line and index row updated. Open a pull request from the base branch to the default branch only if explicitly authorized; otherwise report that as a remaining action. Human review and explicit approval of the exact revision precede any merge; the chosen policy determines the merge actor.
```
