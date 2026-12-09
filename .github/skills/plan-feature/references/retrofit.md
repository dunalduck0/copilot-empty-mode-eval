# Retrofit harness docs (docs only)

Do this in P1 when `AGENTS.md`, `ARCHITECTURE.md`, or `docs/` is missing, partial, or stale. Describe the repo as it is. Do not plan unrequested large refactors.

1. Read entry points, build files, CI config, directory structure, existing docs, and test setup.
2. Write `ARCHITECTURE.md` describing the **current** structure, layers, and import patterns as they are.
3. Write a minimal `AGENTS.md` with real, working commands. Keep only lines whose target exists.
4. Create:
   - `docs/design-docs/core-beliefs.md`, with only the rules the code already follows;
   - `docs/QUALITY_SCORE.md` and `docs/PLANS.md`;
   - `docs/exec-plans/active/`, `docs/exec-plans/completed/`, and `docs/exec-plans/tech-debt-tracker.md`;
   - `docs/design-docs/index.md` and `docs/product-specs/index.md`;
   - `docs/PRODUCT_SENSE.md`, from existing docs and the P4 answers;
   - `docs/RELIABILITY.md` and `docs/SECURITY.md`, when the change has an NF criterion or touches auth or external input.
5. Record each missing gate (gate command, lint, type check, architecture enforcement, doc lint, CI, isolated boot, maintenance trigger) as a `TD-###` entry and as a harness-gap candidate for the plan.

## Templates

Replace `<...>`. Delete sections that do not apply.

### `AGENTS.md` (≤ 120 lines)

```markdown
# AGENTS.md

<One-sentence product purpose.>

## Start here
1. `ARCHITECTURE.md` — structure, layers, import rules as they are.
2. `docs/design-docs/core-beliefs.md` — rules the code follows.
3. Assigned a task: your plan in `docs/exec-plans/active/`; follow the `implement-plan` skill.

## Commands
| Purpose | Command |
|---|---|
| Install | `<cmd>` |
| Run app | `<cmd>` |
| Stop and clean up | `<cmd>` |
| Lint / Typecheck / Test | `<cmd>` / `<cmd>` / `<cmd>` |
| All gates | `<cmd>` |
| Logs | `<path or query>` |

## Where to look
- Product principles: `docs/PRODUCT_SENSE.md`
- Specs: `docs/product-specs/index.md`
- Designs: `docs/design-docs/index.md`
- Plans: `docs/exec-plans/active/`, `docs/PLANS.md`
- Debt: `docs/exec-plans/tech-debt-tracker.md`
- Quality: `docs/QUALITY_SCORE.md`

## Hard rules
- Branch workflow: reuse the branch assigned to the worktree for serial plan and implementation work; do not create, switch, or rename branches, push a task claim, rebase, or task-merge in serial same-branch work. Address a missing or incorrect branch only through an authorized action. Concurrent tasks require genuinely shared, atomic coordination and isolated worktrees; otherwise serialize or report a blocker. Pushes and pull-request creation require explicit authorization. Every merge requires human review and explicit approval of its exact revision. Merging into `<default branch>`: <chosen actor, with authorization, passing required checks, and platform permission>.
```

### `ARCHITECTURE.md` (as found)

```markdown
# Architecture

Owner: <role>   Last verified: <date>

## Overview
<3–6 sentences: purpose, runtime components, data stores, external services.>

## Structure (as found)
| Area / domain | Path | Responsibility | Public interface |
|---|---|---|---|

## Layers (as found)
`<layer> → <layer> → ...`
- Import rule observed: <...>
- Shared code lives in: `<paths>`
- Config and secrets are loaded by: `<mechanism or path>`
- Cross-cutting concerns (auth, telemetry, feature flags, connectors) are reached through: `<interface>` (or: not centralised — TD-###)
- Enforced by: `<lint or test>` (or: not enforced — TD-###)

## Data flow
- <path>: <entry> → <layers> → <store>
```

### `docs/design-docs/core-beliefs.md`

```markdown
# Core Beliefs

Only rules the code already follows. A plan that introduces a rule adds it here.

| # | Rule | Enforced by |
|---|---|---|
| 1 | <rule observed in the code> | `<lint or test>`, or "not enforced — TD-###" |

A rule that is written here and broken again gets a lint or structural test.
```

### `docs/QUALITY_SCORE.md`

```markdown
# Quality Score

Owner: <role>   Last verified: <date> by <plan or maintenance run>

Grades: A exemplary · B good · C gaps · D fragile · F broken · — not assessed

| Area / domain | Code | Tests | Docs | Gaps / debt IDs |
|---|---|---|---|---|

Use one column per layer instead of "Code" if `ARCHITECTURE.md` defines layers.
```

### `docs/PLANS.md`

```markdown
# Plans

Owner: <role>   Last verified: <date>

- Plans are written by a planner agent (`plan-new-repo-v2`, `plan-feature`) and executed by implementer agents (`implement-plan`).
- Small change: a lightweight plan with one task. Larger work: a full exec plan with waves.
- Location: `docs/exec-plans/active/`, moved to `completed/` by the task that closes the plan.
- Progress log entries: `STARTED`, `DONE`, `BLOCKER:`, `DECISION:`, `ROOT CAUSE:`, `PLANNER RESOLVED`.
- Blockers are resolved by re-running the planner on the plan.
- Review bar: correct, maintainable, legible to a future agent. A finding cites an AC, a contract, a lint, or a core belief; other style preferences are not findings.
- Recurring: maintenance run (`plan-feature`: doc gardening and garbage collection) every <cadence>; triggered by `<job>` (or: not triggered — TD-###).
```

### `docs/exec-plans/tech-debt-tracker.md`

```markdown
| ID | Area | Description | Impact | Introduced by | Status |
|---|---|---|---|---|---|
| TD-001 | <area / layer> | <...> | low / med / high | <plan> | open |
```

### Indexes

```markdown
<!-- docs/design-docs/index.md -->
# Design docs
| Doc | Status (draft / accepted / superseded) | Last verified against code | Summary |
|---|---|---|---|
| `core-beliefs.md` | accepted | <date> | Rules the code follows and their enforcement |

<!-- docs/product-specs/index.md -->
# Product specs
| Spec | Status | Plan | Summary |
|---|---|---|---|
```

### `docs/PRODUCT_SENSE.md`

```markdown
# Product Sense

Owner: <role>   Last verified: <date>

## Users and their jobs
- <user>: <what they are trying to get done>

## Principles (priority order: when two conflict, the higher one wins)
1. <principle>

## Voice and copy
- <tone, terminology, wording rules for user-facing text>

## Non-goals
- <what this product deliberately does not do>
```

### `docs/RELIABILITY.md` (when the change has an NF criterion)

```markdown
# Reliability

Owner: <role>   Last verified: <date>

## Budgets
| Path / journey | Budget | Verified by (command or query) |
|---|---|---|

## Rules (as found, plus any this plan introduces)
- Outbound call timeout: <N> ms.
- Retries: <policy>.
- Health/readiness: `<cmd>`.
```

### `docs/SECURITY.md` (when the change touches auth or external input)

```markdown
# Security

Owner: <role>   Last verified: <date>

- Secrets: <how they are loaded>; never committed, logged, or returned.
- Input: parsed and bounded (size, type, range) at the boundary.
- AuthN/Z: every endpoint or command declares its required permission; the denied case is tested.
- Logs: no PII or tokens.
- Data access: parameterised queries only; no string-built SQL or shell commands.
```
