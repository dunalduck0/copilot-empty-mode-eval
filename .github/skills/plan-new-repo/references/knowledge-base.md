# Knowledge-base templates

Create every file in the layout below, each from its template. Replace `<...>`. Delete sections that do not apply.
Fill `<owner>` with the confirmed documentation owner or the assumed role selected in P1 of the skill.

---

## Repository knowledge layout

```
AGENTS.md
ARCHITECTURE.md
README.md                       # created by a Phase 0 task
docs/
├── design-docs/
│   ├── index.md
│   └── core-beliefs.md
├── exec-plans/
│   ├── active/
│   ├── completed/
│   └── tech-debt-tracker.md
├── generated/                  # filled by the Phase 0 generator
├── product-specs/
│   └── index.md
├── references/                 # llms.txt-style references for key dependencies
├── PLANS.md
├── PRODUCT_SENSE.md
├── QUALITY_SCORE.md
├── RELIABILITY.md
├── SECURITY.md
├── DESIGN.md                   # UI only
└── FRONTEND.md                 # UI only
```

---

## `AGENTS.md` (≤ 120 lines)

```markdown
# AGENTS.md

<One-sentence product purpose.>

## Start here
1. `ARCHITECTURE.md` — domains, layers, allowed imports.
2. `docs/design-docs/core-beliefs.md` — golden rules.
3. Assigned a task: use the required `implement-plan` skill and follow your plan in `docs/exec-plans/active/`. If the skill is unavailable, stop and report the prerequisite; it must not override the plan's merge approval or permission rules.

## Commands
| Purpose | Command |
|---|---|
| Install | `<setup cmd>` |
| Run app in isolation | `<dev cmd>`  (env: `PORT`, `DATA_DIR`) |
| Stop and clean up | `<stop cmd>` |
| Health check | `<health cmd>` |
| Format / Lint / Typecheck | `<cmd>` / `<cmd>` / `<cmd>` |
| Test: unit / integration | `<cmd>` / `<cmd>` |
| All gates | `<check cmd>` |
| Seed data | `<seed cmd>` |
| Query logs | `<logs cmd>` |
| Query metrics / traces | see `docs/RELIABILITY.md` |
| Drive a budgeted path / run evals (when present) | `<workload cmd>` / `<eval cmd>` |
| UI snapshot (UI only) | `<ui:snapshot cmd>` with a named journey, or a route and action list |
| Regenerate docs | `<docs cmd>` |

## Where to look
- Product principles: `docs/PRODUCT_SENSE.md`
- Specs: `docs/product-specs/index.md`
- Designs: `docs/design-docs/index.md`
- Plans: `docs/exec-plans/active/`, `docs/PLANS.md`
- Debt: `docs/exec-plans/tech-debt-tracker.md`
- Reliability / Security / Quality: `docs/RELIABILITY.md`, `docs/SECURITY.md`, `docs/QUALITY_SCORE.md`
- Frontend / Design system (UI only): `docs/FRONTEND.md`, `docs/DESIGN.md`
- Dependency references: `docs/references/`
- Generated (do not edit by hand): `docs/generated/`
- Agent scripts: `<path>`

## Hard rules
- Respect the layer order; the architecture lint must pass.
- External data enters as typed shapes, parsed at the boundary.
- Structured logging only. No secrets in code.
- `TODO` only as `TODO(TD-###)`.
- `<check cmd>` green before any commit.
- Branch workflow: reuse the branch assigned to the worktree for serial plan and implementation work; do not create, switch, or rename branches, push a task claim, rebase, or task-merge in serial same-branch work. Address a missing or incorrect branch only through an authorized action. Concurrent tasks require genuinely shared, atomic coordination and isolated worktrees; otherwise serialize or report a blocker. Pushes and pull-request creation require explicit authorization. Every merge requires human review and explicit approval of its exact revision. Merging into `<default branch>`: <chosen actor; default: planner agent only with separate authorization, passing required checks, and platform permission>. A changed revision requires fresh approval; otherwise stop and report the blocker.
```

---

## `ARCHITECTURE.md`

````markdown
# Architecture

Owner: <owner>   Last verified: <date>

## Overview
<3–6 sentences: purpose, runtime components, data stores, external services.>

## Directory tree
```
src/
├── app/          # wiring only: entry point, route registry, dependency injection
├── <domain>/
│   ├── types/
│   ├── config/
│   ├── repo/
│   ├── service/
│   ├── runtime/
│   └── ui/
├── providers/    # auth, telemetry, feature flags, external connectors
└── utils/        # pure helpers, no domain imports
```

## Domains
| Domain | Path | Responsibility | Public interface |
|---|---|---|---|

## Layers
`types → config → repo → service → runtime → ui`
- `types`: shapes, schemas, parsers, error types. No I/O.
- `config`: typed config loading.
- `repo`: persistence and external data access.
- `service`: business logic.
- `runtime`: handlers, jobs.
- `ui`: presentation only.

## Allowed edges
- Within a domain: a layer imports only layers to its left.
- Cross-cutting concerns (auth, telemetry, feature flags, external connectors) are reached only through `providers`. `providers` imports only `utils`; within a domain only `service`, `runtime`, and `ui` import it.
- Shared code lives in `utils` (pure; imports no domain) and `providers`.
- Cross-domain: only `<domain>/types` and `<domain>/service`.
- `app` may import any `<domain>/runtime`, `<domain>/ui`, and `providers`. Nothing imports `app`.
- Config and secrets are loaded only by each domain's `config` layer; `providers` loads its own in `providers/config`.
- Enforced by: `<tool + config path>`.

## Data flow
- <path>: <entry> → <layers> → <store>

## External dependencies
| Dependency | Version | Purpose | Reference |
|---|---|---|---|
````

---

## `docs/design-docs/core-beliefs.md`

```markdown
# Core Beliefs

| # | Rule | Enforced by |
|---|---|---|
| 1 | The repo is the system of record: decisions, specs, and plans are files in the repo. | doc lint |
| 2 | External data enters as typed shapes: parsed at the boundary, or through a typed SDK. Never guess a shape. | `<lint rule>` |
| 3 | Shared utilities over hand-rolled helpers. | `<duplicate-code tool>` or task review |
| 4 | Structured logging through `<logger>` only. | `<lint rule>` |
| 5 | Layer direction per `ARCHITECTURE.md`. | `<architecture lint>` |
| 6 | File ≤ 400 lines (tests ≤ 800); function ≤ 60 lines. | `<lint rule>` |
| 7 | Naming: `<conventions for schemas, types, files, tests>`. | `<lint rule>` |
| 8 | No secrets in code; config and secrets only through `config`. | `<secret scanner>` |
| 9 | `TODO` must cite `TD-###`. | `<lint rule>` |
| 10 | New dependencies are justified in a plan's decision log. | plan self-review |
| 11 | Reliability rules in `RELIABILITY.md` (outbound calls set a timeout). | `<lint rule>` |

A rule that is written here and broken again gets a lint or structural test.
```

---

## Indexes

```markdown
<!-- docs/design-docs/index.md -->
# Design docs
| Doc | Status (draft / accepted / superseded) | Last verified against code | Summary |
|---|---|---|---|
| `core-beliefs.md` | accepted | <date> | Golden rules and their enforcement |

<!-- docs/product-specs/index.md -->
# Product specs
| Spec | Status | Plan | Summary |
|---|---|---|---|
```

---

## `docs/PRODUCT_SENSE.md`

```markdown
# Product Sense

Owner: <owner>   Last verified: <date>

## Users and their jobs
- <user>: <what they are trying to get done>

## Principles (priority order: when two conflict, the higher one wins)
1. <principle>

## Voice and copy
- <tone, terminology, wording rules for user-facing text>

## Non-goals
- <what this product deliberately does not do>
```

---

## `docs/RELIABILITY.md`

```markdown
# Reliability

Owner: <owner>   Last verified: <date>

## Budgets
| Path / journey | Budget | Verified by (command or query) |
|---|---|---|
| Startup | < <N> ms | `<cmd>` |
| <critical journey> | no span > <N> ms | `<cmd>` |

## Critical user journeys
1. <journey>: <steps>

## Rules
- Outbound call timeout: <N> ms.
- Retries: idempotent operations only, exponential backoff, max <N>.
- Every handler logs its request ID and outcome.
- Health/readiness: `<health cmd>`. Graceful shutdown required.
```

---

## `docs/SECURITY.md`

```markdown
# Security

Owner: <owner>   Last verified: <date>

- Secrets: only through `config`, from env or a secret store; never committed, logged, or returned.
- Input: parsed and bounded (size, type, range) at the boundary.
- AuthN/Z: every endpoint or command declares its required permission; the denied case is tested.
- Logs: no PII or tokens; redact with `<helper>`.
- Dependencies: lockfile committed; `<audit cmd>` in CI.
- Data access: parameterised queries only; no string-built SQL or shell commands.
```

---

## `docs/PLANS.md`

```markdown
# Plans

Owner: <owner>   Last verified: <date>

- Plans are written by a planner agent and executed by implementer agents using the required `implement-plan` skill and following the plan. If the skill is unavailable, implementation is blocked until it is available.
- Small change: a lightweight plan with one task. Larger work: a full exec plan with waves.
- Location: `docs/exec-plans/active/`, moved to `completed/` by the task that closes the plan.
- Progress log entries: `STARTED`, `DONE`, `BLOCKER:`, `DECISION:`, `ROOT CAUSE:`, `PLANNER RESOLVED`.
- Blockers are resolved by re-running the planner on the plan.
- Review bar: correct, maintainable, legible to a future agent. A finding cites an AC, a contract, a lint, or a core belief; other style preferences are not findings.
- Recurring: maintenance run (`plan-feature`: doc gardening and garbage collection) every <cadence>; triggered by `<job>`.
```

---

## `docs/QUALITY_SCORE.md`

```markdown
# Quality Score

Owner: <owner>   Last verified: <date> by <plan or maintenance run>

Grades: A exemplary · B good · C gaps · D fragile · F broken · — not built

| Domain | types | config | repo | service | runtime | ui | Tests | Docs | Gaps / debt IDs |
|---|---|---|---|---|---|---|---|---|---|
```

---

## `docs/exec-plans/tech-debt-tracker.md`

```markdown
| ID | Area | Description | Impact | Introduced by | Status |
|---|---|---|---|---|---|
```

---

## `docs/DESIGN.md` and `docs/FRONTEND.md` (UI only)

```markdown
<!-- docs/DESIGN.md -->
# Design system

Owner: <owner>   Last verified: <date>

- Tokens (colours, spacing, typography): defined in `<path>`.
- Components to reuse: `<path>`. Add a component only when none fits.
- Every screen handles: loading, empty, error, success.
- Accessibility minimum: <standard, keyboard use, contrast>.

<!-- docs/FRONTEND.md -->
# Frontend conventions

Owner: <owner>   Last verified: <date>

- Component structure and naming: <...>
- State management: <...>
- Data fetching: typed client; responses parsed at the boundary.
- Routing: <...>
- Tests: unit in `<location>`; journeys with `<ui:snapshot cmd>`. Named journeys: <list>.
```
