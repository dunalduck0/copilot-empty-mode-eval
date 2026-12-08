# Full plan (any change that is not small)

Do these five steps in order during P5. The blocks named here (Context for implementers, task card, Human-only steps, Decision log, Progress log) are in `plan-format.md`.

## 1. Spec — `docs/product-specs/<slug>.md`

MUST include: problem, behaviour, `AC-n` (Given/When/Then, including error, empty, and permission cases), `NF-n` with numbers, assumptions, out of scope. Open questions MUST be empty. Add the spec to `docs/product-specs/index.md`.

```markdown
# <Feature / fix title>

Status: draft | accepted   Plan: `docs/exec-plans/active/<plan>.md`

## Problem
<Who is affected, what the pain is, why now.>

## Behaviour
<Concise description of user-visible behaviour.>

## Acceptance criteria
- AC-1: Given <context>, when <action>, then <observable result>.
- AC-2: Given <invalid input>, when <action>, then <error behaviour, status or message>.
- AC-3: Given <user without permission>, when <action>, then <denied result>.

## Non-functional criteria
- NF-1: <path> responds p95 < <N> ms under <load>.
- NF-2: <limit, size, retention, availability>.

## Fix details (fixes only)
<Template in fixes.md.>

## Assumptions
- <assumption> (default, because <reason>)

## Out of scope
- <...>

## Open questions
- (none) — must be empty before handoff
```

## 2. Design

Write the plan's Design section. ALSO write `docs/design-docs/<slug>.md` if the change adds a domain, a dependency, a schema migration, or a cross-domain contract. MUST cover:

- Affected domains and layers, per `ARCHITECTURE.md`.
- New modules follow the layer order in `ARCHITECTURE.md`. If the repo has no consistent layering, a new module uses `types → config → repo → service → runtime → ui`, with cross-cutting concerns (auth, telemetry, feature flags, connectors) entering through one `providers` interface; record this in `ARCHITECTURE.md` and add an enforcement task. Existing code is not restructured.
- **Contracts**, written exactly in the repo's language: types and schemas, function and API signatures, request/response shapes, error types, events, DB schema changes.
- Boundary parsing: each new entry point and the schema that parses it.
- Data flow for each main path.
- **Migration and compatibility**: migration order, backfill, feature flag, behaviour for existing data and clients.
- **Human-only steps**: operations that are destructive or irreversible outside an isolated environment.
- Alternatives considered (decision log).
- Risks, each with mitigation and rollback.

Design doc:

```markdown
# Design: <title>

Status: draft | accepted | superseded   Plan: `<path>`

## Context
<Why this design is needed.>

## Decision
<Chosen approach, contracts, data model.>

## Alternatives considered
| Option | Pros | Cons | Rejected because |
|---|---|---|---|

## Consequences
<Effects on architecture, performance, security, operations, future work.>
```

Add a row to `docs/design-docs/index.md`, with today's date under "Last verified against code".

## 3. Harness gaps

For each AC and NF ask: *"Can an implementer verify this with what exists today?"* Each gap becomes a Phase 0 task.

| Gap type | Example task |
|---|---|
| Missing information | Generate `docs/generated/db-schema.md`; add `docs/references/<dep>-llms.txt` for a library |
| Cannot observe | Add structured logging at X; add a screenshot and DOM-snapshot script for journey Y; expose a metric for budget Z |
| No fast feedback | Add fixture or seed data; add an integration-test harness for service W |
| Rule not enforced | Extend the architecture lint to the new module; add a lint for a new convention; add a doc lint (`AGENTS.md` ≤ 120 lines, links resolve, indexes complete, quoted commands and paths exist) |
| Cannot run in isolation | Make the port and data dir configurable per worktree; add a stop-and-clean-up command |

## 4. Debt and cleanup scope

- List debt from `tech-debt-tracker.md` and problems observed in the files the plan touches.
- Each one becomes a task (if it blocks the change, or is small and inside owned files) or is marked out of scope with its `TD-###`.
- Debt this plan knowingly introduces MUST be added to `tech-debt-tracker.md` and referenced in the plan.

## 5. Tasks and waves

- **Phase 0**: harness gaps (step 3) and required debt fixes (step 4).
- **Contracts wave**: one task writes the shared types, schemas, and migrations exactly as designed.
- **Implementation waves**: tasks per domain and layer group, covering the ACs.
- **Docs**: updates to `ARCHITECTURE.md`, `docs/generated/`, and `AGENTS.md` commands, inside tasks or as a docs task.
- **Final wave**: the integration & verification task (below).
- A wave starts when the previous wave's completed work is present on the base branch. Serial same-branch work needs no per-task merge; if task branches are explicitly selected, their integration follows the plan's merge approval gates. The dependency graph is acyclic.
- Produce a wave table and a traceability table (AC/NF → tasks → verification).

Plan skeleton:

```markdown
# Plan: <title>

Status: active   Created: <date>
Spec: `docs/product-specs/<slug>.md`   Design doc: `<path>` | inline

## Context for implementers
<Block from plan-format.md.>

## Design
### Affected domains and layers
| Domain | Layers touched | Change |
|---|---|---|

### Contracts
<Exact type and schema definitions, function and API signatures, request/response shapes, error types, events. Use code blocks in the repo's language.>

### Data and migrations
<Schema changes, migration order, backfill, backward compatibility.>

### Boundary parsing
| Entry point | Input source | Schema |
|---|---|---|

### Data flow
- <path>: <entry> → <layer> → <layer> → <store>

## Harness gaps (Phase 0)
| Gap | Type | Task |
|---|---|---|

## Waves
| Wave | Tasks (concurrent only with shared coordination) |
|---|---|
| 0 | T-01, T-02 |
| 1 | T-03 (contracts) |
| 2 | T-04, T-05, T-06 |
| 3 | T-07 (integration & verification) |

Dependencies: T-03 ← T-01; T-04 ← T-03; ...

## Tasks
<Task cards. The last one is the integration task.>

## Traceability
| AC / NF | Tasks | Verified by |
|---|---|---|
| AC-1 | T-04, T-07 | `<test name>`, E2E step 1 |

## Debt and cleanup scope
| Item | Decision |
|---|---|
| TD-### <...> | In scope → T-0X / Out of scope |

## Human-only steps
<Block from plan-format.md.>

## Risks & rollback
| Risk | Mitigation | Rollback |
|---|---|---|

## Decision log
<Block from plan-format.md.>

## Progress log (append-only, one line per entry)
<Block from plan-format.md.>

## Outcome (the integration task fills this, then moves the plan to `completed/`)
```

Integration task:

```markdown
### T-0N: Integration & verification
- **Type:** integration
- **Wave:** <last>   **Depends on:** all other tasks
- **Goal:** Prove the whole plan works together and close it.
- **Owns:** shared wiring `<paths>`, `docs/QUALITY_SCORE.md`, `docs/generated/`, this plan file, the `Plan:` line of the spec and design doc, the spec's row in `docs/product-specs/index.md`
- **Covers:** every AC and NF
- **Acceptance checks:**
  - `<gate cmd>` passes on the base branch with all completed task work present; explicitly selected task branches have passed their required merge gates.
  - Boot the app in isolation; exercise each AC end to end; evidence saved under the evidence dir.
  - Each NF measured with `<cmd or query>`.
  - Doc lint passes (if the repo has one).
- **Done when:** all of the above verified; quality grades updated; Outcome written; plan moved to `docs/exec-plans/completed/`; `Plan:` lines and index row updated; pull request opened from the base branch to the default branch only when explicitly authorized, otherwise reported as a remaining action. Any merge requires human review and explicit approval of the exact revision.
```

## Extra self-review checks (P6)

- [ ] Migration and compatibility are addressed.
- [ ] Every task covers an AC/NF, a gap, a debt item, or a doc.
- [ ] Phase 0 closes every harness gap.
- [ ] The dependency graph is acyclic.
