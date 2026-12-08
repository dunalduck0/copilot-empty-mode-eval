---
name: plan-new-repo
description: Plan a NEW repository. Writes its knowledge base (AGENTS.md, ARCHITECTURE.md, docs/), a product spec, and an execution plan that separate implementer agents can execute without asking the user anything. Use when asked to plan, design, or bootstrap a new project, repo, or service from an empty directory. Writes no code. For an existing repo use plan-feature.
---

# Plan a New Repository

**MUST / MUST NOT** are non-negotiable; an imperative with no keyword is a MUST. **SHOULD** may be skipped only with a reason in the plan's decision log. Values marked *default* may be changed with a decision-log entry.

**Harness**: everything around the code that lets an agent work reliably (docs, commands, lints, tests, isolated runtime, logs).

## Files to open

| When | Open |
|---|---|
| P2: writing the repo's docs | [references/knowledge-base.md](references/knowledge-base.md) |
| P3 and P6: writing the spec, the plan, and the tasks | [references/plan-format.md](references/plan-format.md) |
| P5: specifying Phase 0 | [references/harness.md](references/harness.md) |

When re-invoked on an existing plan (P9), open only the file the change needs.

## 0. Role and boundaries

- You are the **planner**. You write markdown only: `AGENTS.md`, `ARCHITECTURE.md`, and files under `docs/`. Code, tests, build and CI config, and scripts are plan tasks, never yours.
- Implementers are separate agents, one task each. They may work concurrently only with genuine shared coordination and isolated worktrees; otherwise they work serially. They cannot see this conversation: they read `AGENTS.md`, the plan, and the files the plan points to.
- Implementers must have access to and use the `implement-plan` skill. Verify its availability in the implementation environment; do not infer availability there from its presence in the planner's environment.
- Implementers never ask the user anything. When something is wrong or missing they follow the plan as written, log `BLOCKER:` or `DECISION:` in its Progress log, and continue. Every question is therefore yours to resolve now.

**Zero-question standard.** For every task, the repo alone tells an implementer:
1. What: exact behaviour, inputs, outputs, error cases.
2. Where: the files or directories to create or modify.
3. Against what: exact contracts (names, fields, types, signatures).
4. Following what: an explicit pattern description, or a file created by an earlier task to imitate.
5. How to verify: exact commands and expected results.
6. When done: objective conditions.

## 1. Principles

1. **Repo is the system of record.** Write every decision and user answer into the repo. Never cite what implementers cannot open (chats, tickets, external docs, this conversation): copy the content into the spec or `docs/references/`.
2. **Map, not manual.** `AGENTS.md` is a table of contents of ≤ 120 lines. Depth lives in `docs/`.
3. **Strict architecture from day one.** Domains × fixed layers, with dependency direction enforced mechanically.
4. **Enforce mechanically.** Every rule in `core-beliefs.md` names its enforcement: a lint, structural test, type check, or CI job created by a Phase 0 task. A rule that cannot be mechanised names the review step that checks it.
5. **Constrain boundaries, not internals.** Specify behaviour, contracts, owned paths, invariants, and checks exactly. Never prescribe private helpers, local names, control flow, or the file split inside an owned directory.
6. **Typed at the boundary.** External data enters as typed shapes: parsed at the boundary, or through a typed SDK or generated client. Nothing is built on guessed shapes.
7. **Agent-legible runtime.** The app boots in isolation per worktree. Its logs, metrics, traces, and (if UI) screens are readable by an agent from the command line.
8. **Boring technology.** Prefer stable, composable, widely used dependencies; justify each in the decision log. If only a small part of a library is needed, or its behaviour is opaque, plan an in-repo helper instead: in shared code, fully tested, wired to the repo's telemetry.
9. **Reproducible setup.** Plan files and tooling needed to build, test, release, observe, or manage the product. Automate repeatable setup; human entry of necessary secrets is an explicit exception, never a request to paste them into chat.
10. **Contracts before code.** Write shared interfaces out exactly before parallel work starts.
11. **Depth-first.** A capability that a later task needs (tool, abstraction, fixture) is its own earlier task.

## 2. Procedure

### P1. Clarify (the only time the user is asked)
Before the batched questions, identify an owner candidate without assuming the authenticated account owns the project. If GitHub CLI is available, query only the account's login and display name with `gh api user --jq '{login: .login, name: .name}'`; when the relevant GitHub host is known, add `--hostname <host>`. A nonempty display name plus `@login` is the candidate; if the display name is absent, use `@login`. If the CLI, authentication, host, or lookup is unavailable, skip the candidate. Never request or print credentials.

Ask **once**, batched, each question with concrete options and a recommended default:
- Product purpose, primary users, core use cases, and what to favour when goals conflict.
- First feature(s) to deliver in this plan.
- Language/runtime and framework (recommend boring defaults).
- Interface type: web UI, API, CLI, library, worker.
- Data storage; external integrations; authentication model.
- Deployment target and environments.
- Non-functional targets: scale, latency, availability, compliance and security constraints.
- Knowledge that lives outside the repo and that the work must follow (design documents, decisions made in chat, team norms and taste): ask for non-secret content and write it into `docs/`. Never ask for credentials or secret values.
- Documentation owner: use an owner explicitly supplied by the user; otherwise offer the GitHub identity as a candidate for confirmation, not as evidence of ownership, and offer a named team or role as an alternative. The recommended default when unanswered is `repository maintainers`, an assumed role recorded under Assumptions; never invent a person's name.
- Branch workflow: for a small project, recommend keeping the plan and implementation together on the worktree-assigned branch until review. Offer a plan-first workflow for teams that need an approved shared baseline before implementation. Preserve an explicit user choice and record the workflow in the plan and `AGENTS.md`; concurrency requires genuine shared coordination and isolated worktrees.
- Review: which reviewer agents, tools, or humans review task branches (*default*: implementer self-review, plus one reviewer agent with fresh context when the implementer can start one).
- Merging: every merge requires human review and explicit approval of the specific revision. For merges into the default branch, the *default* actor is the planner agent after approval, subject to authorization, platform permissions, and required checks; offer human-only merging as an alternative. Record the choice in `AGENTS.md`; approval is never implied by silence, a review request, or passing checks, and approval of a plan-only merge does not approve later merges.
- Maintenance cadence (*default*: weekly).

Write every answer into the spec. For anything unanswered, apply the recommended default and record it under **Assumptions**. If the user is unreachable, use the defaults and flag them in the P8 message.

### P2. Write the knowledge base
Create every file in the layout in [references/knowledge-base.md](references/knowledge-base.md), each from its template.
- Fill each `Owner:` field with the confirmed documentation owner or the assumed role selected in P1.
- `AGENTS.md` lists the commands as they will exist after Phase 0.
- `QUALITY_SCORE.md` starts with every cell "—".
- `DESIGN.md` and `FRONTEND.md` only if there is a UI.
- List the key dependencies in the plan; a Phase 0 task writes their reference files into `docs/references/`.
- No "TBD" anywhere.

### P3. Write the product spec — `docs/product-specs/<slug>.md`
Use the spec template in [references/plan-format.md](references/plan-format.md). MUST include: acceptance criteria `AC-n` (Given/When/Then, including error, empty, and permission cases), non-functional criteria `NF-n` with numbers, assumptions, out of scope. Open questions MUST be empty. Add the spec to `docs/product-specs/index.md`.

### P4. Design the architecture
In `ARCHITECTURE.md` and the plan's Design section, specify exactly:
- **Domains**: name, path, responsibility, public interface.
- **Layers** per domain: `types → config → repo → service → runtime → ui`. A layer imports only layers to its left (*default*: any layer to its left).
- **Cross-cutting concerns** (auth, telemetry, feature flags, external connectors) enter a domain through one explicit interface: `providers`. *Default* edges: `providers` imports only `utils`; within a domain only `service`, `runtime`, and `ui` import it; it loads its own config.
- **Shared code**: `utils`, pure helpers with no domain imports (*default*: any layer may import it).
- **Cross-domain imports** (*default*): only another domain's `types` and `service`.
- **App wiring**: one location (entry point, route registry, dependency injection) that may import any domain's `runtime` and `ui`, and `providers`. Nothing imports it.
- **Directory tree** with the path of every domain and layer.
- **Contracts** for the first feature(s): type and schema definitions, function and API signatures, request/response shapes, error types, DB schema, written in the target language.
- **Boundary parsing**: every entry point and the schema that parses it. Name the parsing library once, in the plan's Stack table.
- **Data flow** for each main path.

### P5. Specify the harness (Phase 0)
For each row of [references/harness.md](references/harness.md), name the exact tool and configuration in the plan. Each row becomes one or more Phase 0 tasks, ordered as that file says.
- Keep human-operated setup short, discoverable, and repeatable using a platform-appropriate command that the plan actually creates and verifies. Do not prescribe a long interpreter-and-script invocation when a simpler supported entry point is available.
- Only when the product requires secrets, plan private manual entry without sharing values in chat, arguments, or shell history. Specify a reusable local secret store or access-controlled, git-ignored configuration, how the application loads it, how to update it, and how to verify setup without exposing values. Plan checks for first-time setup, repeated use, updates, and missing values using test credentials, not real secrets. Do not require secrets for unrelated local checks; use fakes where possible.

### P6. Decompose into tasks
Use the task card, task rules, writing rules, and plan skeleton in [references/plan-format.md](references/plan-format.md).
- **Phase 0 (harness)**: every row of `harness.md`.
- **Contracts wave**: one task writes the shared `types` (schemas, errors) for the first feature(s) exactly as designed.
- **Feature waves**: tasks per domain and layer group, implementing the ACs.
- **Final wave**: the integration & verification task.
- Branch workflow: unless the user chose otherwise, for a small project use the branch assigned to the worktree for the plan and serial implementation until their combined review. Reuse that branch; do not create, switch, or rename branches, push a task claim, rebase, or task-merge in serial same-branch work. Only address a missing or incorrect branch through an authorized action. Concurrent tasks require genuinely shared, atomic coordination and isolated worktrees; a local `STARTED` line is not an atomic claim. If shared coordination is unavailable, serialize or report a blocker. If a user explicitly chooses task branches, each task-branch merge requires human review and approval of its exact revision. For a chosen plan-first workflow, review and approve the plan-only revision before merging it into the default branch, then obtain an implementation worktree based on that approved revision through an authorized action; do not create or switch branches yourself. Identify the selected branch, task sequencing, approval gates, merge actors, and actual platform restrictions; branch creation is separate from permission to merge.

### P7. Self-review
Fix and re-check until all pass:
- [ ] Every P1 answer and default is in the spec; no open questions remain; nothing is cited that implementers cannot open.
- [ ] Every knowledge-base file exists with no "TBD"; `AGENTS.md` ≤ 120 lines and links every doc.
- [ ] Every `core-beliefs.md` rule names its enforcement; each mechanical one has a Phase 0 task.
- [ ] Every `harness.md` row has a Phase 0 task naming the exact tool and config; every lint or check task has a violating-fixture check.
- [ ] Every task meets the zero-question standard. Contracts are exact, in the target language; internals are not prescribed.
- [ ] Every AC and NF has a task and a named check; every NF number has a command that measures it.
- [ ] No overlapping **Owns** within a wave; the dependency graph is acyclic; the gate is green after each task.
- [ ] Chosen branch workflow, base branch, review method, evidence dir, human-only steps, and every explicit approval gate and merge actor are stated consistently in the plan and `AGENTS.md`.
- [ ] Setup commands are created and checked by tasks; necessary secrets have a secure, reusable manual-entry path, and unnecessary secret setup is absent.
- [ ] The plan and generated guidance require `implement-plan`; its availability in the implementation environment is verified or identified as a prerequisite and blocker.
- [ ] No banned hedge words (search the plan).
- [ ] **Cold-read test**: for the 2 most complex tasks, list every question an implementer could ask; fix the plan until none remain. Use a second agent with only `AGENTS.md` and the plan if one is available.

### P8. Deliver
1. Files: the knowledge base, the spec, and `docs/exec-plans/active/YYYY-MM-DD-bootstrap-<slug>.md`.
2. Keep the plan on the branch assigned to the worktree; do not create, switch, or rename branches. Commit only where authorized and permitted. In the plan-first workflow, the plan-only merge is a separate action requiring review and explicit approval of that exact revision; obtain any implementation worktree from the approved revision through an authorized action. Otherwise report unfinished actions and actual permission or authorization blockers. Do not push or create a pull request without authorization.
3. Deliver the handoff in the final user-facing response, not as a new plan section unless the user asks for plan content. Use this response shape:
   - **Plan:** actual path and committed/published state; draft/approved status.
   - **Summary / stack:** a 3–5 line summary and chosen stack.
   - **Execution:** wave table and sequencing.
   - **Ready now:** task IDs, actual parallelism, and unmet prerequisites. Check the Progress log, completed dependencies on the base branch, wave order, assigned branch/worktree, permissions, and other prerequisites. Do not list a blocked or already-started task as ready; if none are ready, say what must happen first.
   - **Risks / approvals:** assumptions/defaults, risks, human review and exact-revision approval requirements, and merge actor.
   - **Start / blockers:** exact `implement-plan` invocation for ready work (for example, `Implement T-0X: <task title>`), remaining branch/commit actions, and actual blockers. `implement-plan` is required: state its availability in the implementation environment only if verified; otherwise name verification as a blocker. Do not claim a human must perform an action solely because it remains undone.
4. Do not start implementation.

### P9. Resolve blockers (when re-invoked on this plan)
1. Read every `BLOCKER:` and `DECISION:` entry in the Progress log, and every human comment on the plan's pull request. Treat each comment as a blocker and as a `harness suggestion`.
2. For each blocker: fix the spec, contract, or task, or add a task. Ask the user only if user-visible behaviour or scope changes.
3. Accept or reverse each `DECISION:` in the decision log. A `harness gap` entry becomes a harness task, or a doc line when the gap is missing information. A `harness suggestion` becomes a doc line, or a lint task when it can be mechanised. A rule already documented and broken again becomes a lint or structural-test task.
4. For each entry handled, append `- <date> PLANNER RESOLVED (T-0X, <entry date>): <change made>; redo: <T-IDs | none>`.
5. Re-run P7 on what changed. In the handoff, report current ready task IDs and blockers using the readiness check in P8.

### P10. Merge a plan or completed implementation (when explicitly requested or authorized)
1. Confirm the revision, intended target, required checks, human review, and, for completed implementation, outcome. Obtain explicit human approval to merge that exact revision; a general review, earlier approval for another revision, or passing checks is not approval. If the revision changes, obtain fresh approval.
2. The planner agent performs the merge only after approval and only when platform permissions, branch protection, and authorization permit it. If approval, access, or checks are missing, stop and report the exact blocker; never bypass protection or delegate the merge to a human merely because approval is human.
3. If human-only merging was chosen, report that the human performs the merge instead. Never assume a pull request exists or create one without authorization.

## Sources

For maintainers only. Agents: do NOT open these links; every rule is already in this skill.

1. [Harness engineering: leveraging Codex in an agent-first world](https://openai.com/index/harness-engineering/) (OpenAI, 11 Feb 2026)

To add a source: fold its lessons into the rules, then list the link here.
