---
name: plan-feature
description: Plan a feature, fix, or other change in an EXISTING repository, or run a maintenance pass (stale docs, code drift). Writes a spec and an execution plan (a one-task lightweight plan for small changes) that separate implementer agents can execute without asking the user anything. Use when asked to plan, spec, design, scope, or break down work in an existing codebase, or to clean it up. Writes no code. For a new repo use plan-new-repo-v2.
---

# Plan a Change in an Existing Repository

**MUST / MUST NOT** are non-negotiable; an imperative with no keyword is a MUST. **SHOULD** may be skipped only with a reason in the plan's decision log. Values marked *default* may be changed with a decision-log entry.

**Harness**: everything around the code that lets an agent work reliably (docs, commands, lints, tests, isolated runtime, logs).

## Files to open

Open a file only when its row applies.

| When | Open |
|---|---|
| Writing any plan (P5) | [references/plan-format.md](references/plan-format.md) |
| The change is not small (P3) | [references/full-plan.md](references/full-plan.md) |
| The request is a fix: bug, regression, incident (from P2 on) | [references/fixes.md](references/fixes.md) |
| `AGENTS.md`, `ARCHITECTURE.md`, or `docs/` is missing, partial, or stale (P1) | [references/retrofit.md](references/retrofit.md) |
| The request is a maintenance run: doc gardening, garbage collection | [references/maintenance.md](references/maintenance.md), in place of P3 and P5 |

When re-invoked on an existing plan (P8), open only the files the change needs: `plan-format.md` to add or change a task, `full-plan.md` to add an integration task.

## 0. Role and boundaries

- You are the **planner**. You write markdown only: `AGENTS.md`, `ARCHITECTURE.md`, and files under `docs/`. Code, tests, CI config, and scripts are plan tasks, never yours.
- You MAY run existing commands (tests, the app, scripts) and read logs to investigate, without changing tracked files or real data.
- Implementers are separate agents, one task each. They may work concurrently only with genuine shared coordination and isolated worktrees; otherwise they work serially. They cannot see this conversation: they read `AGENTS.md`, the plan, and the files the plan points to.
- Implementers never ask the user anything. When something is wrong or missing they follow the plan as written, log `BLOCKER:` or `DECISION:` in its Progress log, and continue. Every question is therefore yours to resolve now.

**Zero-question standard.** For every task, the repo alone tells an implementer:
1. What: exact behaviour, inputs, outputs, error cases.
2. Where: the files or directories to create or modify.
3. Against what: exact contracts (names, fields, types, signatures).
4. Following what: a concrete existing file to imitate.
5. How to verify: exact commands and expected results.
6. When done: objective conditions.

## 1. Principles

1. **Repo is the system of record.** Write every decision and user answer into the repo. Never cite what implementers cannot open (chats, tickets, external docs, this conversation): copy the content into the spec or `docs/references/`.
2. **Follow the real architecture.** Respect existing domains, layers, and conventions. No invented ideal architecture, no unrequested refactors.
3. **Constrain boundaries, not internals.** Specify behaviour, contracts, owned paths, invariants, and checks exactly. Never prescribe private helpers, local names, control flow, or the file split inside an owned directory.
4. **Contracts before code.** Write shared interfaces out exactly before parallel work starts.
5. **Every requirement is testable.**
6. **Enforce mechanically.** A rule the change introduces gets a lint or test task. A rule that cannot be mechanised names the review step that checks it.
7. **Plan the harness gaps.** Whatever implementers need in order to verify their work, but lack, is an early task.
8. **Typed at the boundary.** External data enters as typed shapes: parsed at the boundary, or through a typed SDK or generated client. Nothing is built on guessed shapes.
9. **Boring technology.** Prefer stable, composable, widely used dependencies; justify each new one in the decision log. If only a small part of a library is needed, or its behaviour is opaque, plan an in-repo helper instead: in shared code, fully tested, wired to the repo's telemetry.
10. **Everything is in the repo.** Whatever the change needs in order to be built, tested, released, or observed is a file created by a task (CI config, release tooling, internal tools, dashboard definitions, evaluation harnesses, scripts). No manual setup steps.
11. **Bounded scope.** Cleanup in touched areas is an explicit task or explicitly out of scope.
12. **Depth-first.** A capability that a later task needs (tool, abstraction, fixture) is its own earlier task.

## 2. Procedure

### P1. Check harness state
If `AGENTS.md`, `ARCHITECTURE.md`, and `docs/` exist, are complete, and are current, continue. Otherwise retrofit them first: [references/retrofit.md](references/retrofit.md).

### P2. Load context
1. Read `AGENTS.md`, `ARCHITECTURE.md`, `docs/design-docs/core-beliefs.md`, and `docs/PRODUCT_SENSE.md` if present.
2. Read only the docs for the affected areas: related product specs, `tech-debt-tracker.md`, `RELIABILITY.md`, `SECURITY.md`, and every active exec plan on the default branch and on each unmerged branch or worktree that could conflict with this work.
3. Read the affected code: types and schemas, services, handlers, UI components, tests.
4. Record: exact commands (gate, tests, run, stop); pattern files to imitate; debt patterns NOT to copy; files owned by other active plans; the review mechanism (*default*: implementer self-review, plus one reviewer agent with fresh context when the implementer can start one).
5. Run the gate command. If it is red: plan a first task that fixes it, or list the failures in the plan's Context as Known-red.
6. Use the branch assigned to the worktree and follow `AGENTS.md`; do not create, switch, or rename branches. If the required branch is missing or incorrect, stop and report it for an authorized action. Merging into the default branch is a human-only step unless `AGENTS.md` allows agents to do it; any merge still requires human review and explicit approval of the exact revision, authorization, passing required checks, and platform permission. If `AGENTS.md` states no merge permission, add it (*default*: human-only).
7. For a fix: do F1 and F2 of `fixes.md` now.

### P3. Size the work
- **Small**: one task; ≤ ~5 files (*default*); no new or changed contract that another task or module depends on; no new dependency; no schema migration; no harness gap (an implementer can verify every AC with what exists today). Write a **lightweight plan**: no separate spec, design doc, waves, or integration task. Its single task verifies its own ACs end to end and closes the plan.
- **Otherwise**: a **full plan**, following [references/full-plan.md](references/full-plan.md).
- If a small-change condition fails while you plan, switch to a full plan.

### P4. Clarify (the only time the user is asked)
- Find the ambiguities that change the design: user-visible behaviour, data model, scope, integrations, permissions, performance targets, migration and compatibility.
- Ask **once**, batched, each question with concrete options and a recommended default.
- In the same batch, ask for rules and decisions the work must follow that exist only in documents, chats, or heads. Write each into `core-beliefs.md`, `ARCHITECTURE.md`, or a design doc.
- Settle design-neutral ambiguities yourself with the conventional option, and record each under **Assumptions**.
- If the user is unreachable, apply the defaults and flag them in the P7 message.

### P5. Write the plan
Use [references/plan-format.md](references/plan-format.md) for the plan file, the task cards, and the task rules. A full plan also follows [references/full-plan.md](references/full-plan.md). A fix also follows [references/fixes.md](references/fixes.md).

### P6. Self-review
Fix and re-check until all pass:
- [ ] Every P4 answer and default is written down; no open questions remain; nothing is cited that implementers cannot open.
- [ ] Every task meets the zero-question standard and names a pattern file to imitate, or describes the pattern.
- [ ] Contracts are exact; internals are not prescribed.
- [ ] The change follows the existing architecture; deviations are justified in the decision log.
- [ ] Security and reliability items are addressed or explicitly not applicable.
- [ ] Every AC and NF has a task and a named check; every NF number has a command that measures it.
- [ ] No overlapping **Owns** within a wave; no conflict with other active plans.
- [ ] Base branch, review method, evidence dir, Known-red list, and human-only steps are stated.
- [ ] No banned hedge words (search the plan).
- [ ] `AGENTS.md` ≤ 120 lines and links any new doc.
- [ ] The extra checks in `full-plan.md` and `fixes.md` pass, when those files apply.
- [ ] **Cold-read test**: for the 2 most complex tasks, list every question an implementer could ask; fix the plan until none remain. Use a second agent with only `AGENTS.md` and the plan if one is available.

### P7. Deliver
1. Commit the plan and every doc you wrote on the branch assigned to the worktree only when authorized and permitted; do not create, switch, or rename branches. Otherwise, tell the user what must happen before implementation starts.
2. Message to the user: file paths; 3–5 line summary; wave table (full plan); assumptions and defaults applied; risks; human-only steps; missing gates still open; decisions needed before implementation starts.
3. Do not start implementation.

### P8. Resolve blockers (when re-invoked on an existing plan)
1. Read every `BLOCKER:`, `DECISION:`, and `ROOT CAUSE:` entry in the Progress log, and every human comment on the plan's pull request. Treat each comment as a blocker and as a `harness suggestion`.
2. For each blocker: fix the spec, contract, or task, or add a task. Ask the user only if user-visible behaviour or scope changes.
3. On a `ROOT CAUSE:` entry: finish the steps in `fixes.md`, then add the fix tasks and an integration task (template in `full-plan.md`).
4. Accept or reverse each `DECISION:` in the decision log. A `harness gap` entry becomes a harness task, or a doc line when the gap is missing information. A `harness suggestion` becomes a doc line, or a lint task when it can be mechanised. A rule already documented and broken again becomes a lint or structural-test task.
5. For each entry handled, append `- <date> PLANNER RESOLVED (T-0X, <entry date>): <change made>; redo: <T-IDs | none>`.
6. Re-run P6 on what changed.

## Sources

For maintainers only. Agents: do NOT open these links; every rule is already in this skill.

1. [Harness engineering: leveraging Codex in an agent-first world](https://openai.com/index/harness-engineering/) (OpenAI, 11 Feb 2026)

To add a source: fold its lessons into the rules, then list the link here.
