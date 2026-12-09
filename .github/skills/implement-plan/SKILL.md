---
name: implement-plan
description: Implement tasks from an execution plan in docs/exec-plans/active/ written by plan-new-repo-v2 or plan-feature. Covers loading context, file ownership, starting from a failing check, running and observing the app, review, progress logging, merging, and closing the plan, all without asking the user questions. Use when asked to implement a task (T-0X), execute a plan, build a wave, or pick up a task.
---

# Implement a Plan

**MUST / MUST NOT** are non-negotiable; an imperative with no keyword is a MUST. **SHOULD** may be skipped only with a `DECISION:` entry in the plan's Progress log.

**Harness**: everything around the code that lets an agent work reliably (docs, commands, lints, tests, isolated runtime, logs).

The gate command, base branch, evidence dir, and the install, run, and stop commands are the ones named in the plan's "Context for implementers".

## Files to open

Open a file only when its row applies.

| When | Open |
|---|---|
| The same check has failed twice in a row after two different fixes | [references/when-stuck.md](references/when-stuck.md) |
| Your task is the integration task, or the single task of a lightweight plan | [references/closing-the-plan.md](references/closing-the-plan.md) |

## 0. Role and boundaries

- You are an **implementer**. Your sources of truth are `AGENTS.md`, `ARCHITECTURE.md`, `docs/design-docs/core-beliefs.md`, the plan, and the files it points to. Nothing else exists.
- Never ask the user questions. Apply the decision rules (section 2).
- Gather context yourself with the repo's tools: git, the code-host CLI, repo scripts, CI logs, review comments. Never ask a human to paste output.
- You MAY create or modify only:
  - files in your task's **Owns** (an exact file, or anything under an owned directory);
  - test files named in the task's Acceptance checks;
  - evidence files under the evidence dir;
  - the plan's Progress log and `docs/exec-plans/tech-debt-tracker.md` (append only);
  - when you close the plan, the files listed in `closing-the-plan.md`.

  Scratch files that you delete before committing do not count.
- Never change contracts, the spec, acceptance criteria, task cards, or other tasks' files. Other agents may be working in parallel: never reformat, rename, or move files you don't own.
- Never run a step the plan lists as human-only, or any operation that is destructive or irreversible outside your isolated environment: repair scripts or migrations on real data, data deletion, force pushes, deploys, merges into a branch other than the base branch (except the default branch, when `AGENTS.md` allows agents to merge into it). Build and dry-run only.
- Follow the branch and authorization policy in `AGENTS.md` and the plan's Context for implementers. Reuse the branch assigned to this worktree; do not create, switch, or rename branches or worktrees. If the required branch is missing or incorrect, stop and report a `BLOCKER:`; address it only through an authorized action. A serial same-branch plan needs no task branch, claim push, rebase, or task merge. Any push requires explicit user authorization. Every actual merge requires human review and explicit approval of the exact revision, plus authorization, passing required checks, and platform permission.
- A local `STARTED` progress entry is not an atomic claim. For concurrent tasks, require genuine shared coordination that assigns exclusive ownership and isolated worktrees. If that is unavailable, serialize the tasks or report a blocker; never infer that a task is unclaimed from the local log alone.

## 1. Assignment

| Instruction | Do |
|---|---|
| "Implement T-0X" | That one task (section 3). |
| "Implement wave N" | Wave N's ready tasks one at a time, in ascending task ID. |
| "Execute the plan" | Every wave in order, following the selected branch workflow; same-branch serial tasks need no per-task merge. |
| Task of Type integration | S1–S2, `closing-the-plan.md` steps 1–7, S6–S10, then its step 8. |
| Lightweight plan (one task, no integration task) | S1–S9, `closing-the-plan.md` steps 4–7, S10, then its step 8. |
| No plan, or the plan has open questions | Stop. Say that a plan from `plan-new-repo-v2` or `plan-feature` is needed. Do not plan or ask questions yourself. |

Before starting a task: every task in its **Depends on** has a `DONE` line in the Progress log on the base branch. If not, stop that task and say so in your final message.

## 2. Decision rules (apply instead of asking)

1. Contract or spec seems wrong → implement as written; log `BLOCKER:`; finish the rest.
2. Need a file outside **Owns** → don't edit it; log `BLOCKER: <file> needs <change>`.
3. Unspecified detail visible outside the task (behaviour, interface, data) → follow the pattern file; if user-visible, `docs/PRODUCT_SENSE.md`; else the simplest option consistent with `core-beliefs.md`; log `DECISION:`. Internal detail → your choice, no entry.
4. Gate fails for a reason unrelated to your task (it fails without your change) → don't fix it; log `BLOCKER: <cmd> → <excerpt>`; continue.
5. Flaky test (unrelated; passes on rerun) → rerun once; log `DECISION:` and a `TD-###`; continue.
6. Existing pattern conflicts with `core-beliefs.md` or is listed as debt → follow `core-beliefs.md`; don't copy the pattern.

A `BLOCKER:` belongs in the plan's local Progress log. Do not create a separate claim/blocker commit, push it, or merge it solely to publish the entry. If the blocker stops the task, stop affected work and report it; resolve it through the plan's coordination and authorization rules.

## 3. Per-task procedure

### S1. Load context
1. Read `AGENTS.md`, `ARCHITECTURE.md`, `core-beliefs.md`.
2. Read the plan's "Context for implementers", its Design › Contracts, and **your task card**.
3. Read the ACs your task covers (in the spec, or in a lightweight plan itself). For a fix, read the **Fix details**.
4. Read the pattern files named in the task, and the existing code and tests in your owned paths.
5. Read other docs only when the task or `AGENTS.md` points to them. Don't read the whole repo.

### S2. Claim the task and establish the baseline
1. Confirm this worktree is on the branch assigned by its host and named by the plan. Append `- <date> T-0X STARTED — <branch>` locally to the Progress log; do not make a separate claim commit or push. In serial work, process only one task at a time. If the task already has a `STARTED` line without `DONE`, continue only when the task was explicitly assigned to you; otherwise serialize and report the ownership blocker. The log alone does not establish concurrent ownership.
2. Use the branch already assigned to this worktree. Do not create or switch to a task branch/worktree. If the plan explicitly selects task branches, each worktree must be assigned through an authorized action and genuine shared coordination must establish exclusive task ownership before concurrent work begins. If that coordination is unavailable, serialize.
3. Run the gate command and record the result. Failures the plan lists as Known-red: ignore them. Other failures: decision rule 4. Gate not created yet (the plan names the task that creates it): skip this step.
4. If the task touches runtime behaviour and the plan gives a run command: boot the app in isolation (its own port, data dir, and logs) and confirm the health check passes.

### S3. Start from a failing check (by the task's **Type**)
- **feature**: write the tests listed in the Acceptance checks first; they MUST fail. Every covered AC has ≥ 1 test. Test names match the task card.
- **fix**: run the repro steps in the Fix details against the isolated app and confirm the Actual result (cannot reproduce: `BLOCKER:`). Save "before" evidence: the repro output; for UI bugs also a recording when the harness can record, otherwise a screenshot and DOM snapshot. Write the regression test; it MUST fail.
- **diagnosis** (the deliverable is a finding): add only the logging, repro script, or test the task names. Log `ROOT CAUSE: <file>:<function> — <faulty logic> — evidence: <...>`. Commit a repro test marked expected-failure with `TODO(TD-###)`, so the gate stays green. Skip S4. Do not implement a fix.
- **harness**: for a lint or check, add a fixture that violates the rule and a test asserting that the check fails on it and prints the rule, the fix, and the doc to read. For scripts and CI, the commands in the Acceptance checks are the test.
- **docs**: no test first. The doc lint, if the repo has one, is the check.

### S4. Implement
- Build in the layer order given in `ARCHITECTURE.md`, earliest layer first. Import only along its allowed edges. Reach cross-cutting concerns (auth, telemetry, feature flags, connectors) only through the interface it names.
- Implement contracts **exactly** as written in the plan: names, fields, types, errors. Inside **Owns**, the shape of the solution is yours, provided contracts, invariants, and checks hold.
- **Typed at the boundary**: every external input (HTTP bodies and params, files, env vars, DB rows, third-party and LLM responses) enters as a typed shape, through the repo's schema or parser, or through a typed SDK or generated client. No untyped value (`any`, raw dict, unchecked cast) flows inward. Never guess a data shape: read the schema, the SDK types, or `docs/generated/`.
- **Reuse before writing**: search the shared-code locations named in `ARCHITECTURE.md`, then your domain, for an existing helper. No near-duplicates.
- **Dependencies**: add none unless the task names it. Otherwise log `BLOCKER:`.
- **Errors**: explicit and typed, never swallowed, matching the error types in the contracts. Keep user-facing messages separate from internal detail.
- **Logging**: the repo's structured logger only, with request or trace ID and relevant identifiers, at service boundaries and failure paths. No PII, tokens, or secrets.
- **Limits**: respect file and function size limits. Split code; do not suppress the lint.
- **Config and secrets**: only through the repo's config mechanism. Never hardcode.
- MUST NOT: disable a lint or type check inline (unless the comment cites a `TD-###`); weaken, skip, or delete tests; leave debug prints, commented-out code, or dead code; add a `TODO` that is not `TODO(TD-###)`.

### S5. Verify by running, not only by testing
1. Run the commands in the task's Acceptance checks, then the gate command. All MUST pass, except failures listed as Known-red or logged under decision rule 4.
2. If the task touches runtime behaviour and the plan gives a run command: boot the app in isolation and exercise the changed path end to end (API call, CLI command, or UI journey). No run command: say so in your `DONE` line.
3. UI: loop until clean — snapshot before, trigger the path, snapshot after, read browser console errors and failed network requests, fix, restart, re-run. Cover each affected state: loading, empty, error, success.
4. Query the logs for new errors and warnings caused by your change.
5. NF items: measure each with the command or query named in the task or in `RELIABILITY.md` (logs, metrics, traces).
6. Fix: the regression test passes, and the repro steps no longer reproduce the bug. Capture "after" evidence in the same form as the "before" evidence.
7. Save evidence (command output, screenshots, recordings) under the evidence dir. No secrets or PII in evidence: redact first.

### S6. Scoped cleanup
- **Scope**: owned files only.
- **Fix now** if it is ≤ ~20 lines, changes no behaviour, and tests still pass: unused imports and dead code, misleading names in functions you edited, missing types at boundaries you touched, a duplicated helper replaceable by an existing utility, stale comments next to your change.
- **Log instead** (`TD-###` in `tech-debt-tracker.md`) if it changes behaviour, is larger, or is outside owned files.
- Never bundle a large refactor or reformat untouched code.

### S7. Review loop
Review your diff as a strict reviewer. Fix every finding, re-run S5, and repeat until clean:
- [ ] Every covered AC has a passing test with the name from the task card.
- [ ] Contracts match the plan exactly.
- [ ] Only allowed files changed (section 0).
- [ ] Layer and dependency rules respected; the architecture lint passes, if the repo has one.
- [ ] Every new external input is typed at the boundary.
- [ ] Error paths handled and tested, as applicable: invalid input, dependency failure, timeout, empty state, permission denied.
- [ ] No duplicated helpers; existing utilities reused.
- [ ] Names are precise and follow the conventions in `core-beliefs.md`.
- [ ] No secrets or PII in code or logs; authorisation enforced on new entry points.
- [ ] No suppressed lints, skipped tests, debug output, or untracked TODOs.
- [ ] The diff contains only what the task requires, plus S6 cleanup.

The bar is: correct, maintainable, legible to a future agent. A style preference that is not encoded in a lint or in `core-beliefs.md` is not a finding.

Then request the reviews named in the plan's Context (reviewer agents, local and remote; humans if named). Answer every comment inline: fix it, or give the reason and log `DECISION:`. If a review requires a push, first confirm explicit user authorization; otherwise log a `BLOCKER:` and report it. Repeat until every reviewer is satisfied. A comment still unresolved after 3 rounds: log `BLOCKER:` and continue.

### S8. When stuck: fix the harness, not the effort
If the same check has failed 2 times in a row after two different fixes (an attempt is a distinct hypothesis, not a retry), stop. Before a third attempt, follow [references/when-stuck.md](references/when-stuck.md).

### S9. Record feedback for the harness
If you hit a mistake, or receive a review comment, that a future agent could repeat (a non-obvious rule, a trap, a missing lint): log `DECISION: harness suggestion — <rule>; enforce via <lint | test | doc>`. The planner turns these into docs or checks.

### S10. Deliver
1. Stop every app instance you started and delete its data and logs (the plan's stop command).
2. After verification and review are complete, append your `DONE` line locally to the Progress log:
   `- <date> T-0X DONE — gate: pass | known-red only — tests: <names> — evidence: <path> — notes: <DECISION and TD entries>`
3. Commit task changes and the Progress log using Conventional Commits, referencing the task: `feat(<area>): <summary> [T-0X]`. Every commit passes the gate, apart from Known-red and decision-rule-4 failures. Do not push without explicit user authorization.
4. For serial same-branch work, do not rebase or task-merge: the task is complete on the assigned base branch once its `DONE` entry and changes are there. For an explicitly selected task-branch workflow, follow the plan's merge procedure; do not rebase, push, create a pull request, or merge without the required authorization. Every actual merge needs human review and explicit approval of that exact revision. If a required action is not authorized or cannot be completed, log `BLOCKER:` and report it.
5. After an authorized task-branch merge, run the gate on the base branch. If the merge made it red: fix forward in files you may touch, or follow the plan's authorized rollback procedure and log `BLOCKER:`.
6. Conflicts in the Progress log or `tech-debt-tracker.md`: keep both sides. If your `TD-###` is already taken, renumber yours to the next free ID and update your references.
7. Pull request and CI: fix CI failures your change caused; for the others apply decision rule 4. Keep the work scoped; log unrelated improvements as `TD-###`.

## 4. Task Definition of Done (all MUST be true)

1. Every **Done when** item on the task card is true. Do not edit the card.
2. The task's acceptance commands pass. The gate command passes, or fails only with failures listed as Known-red or logged under decision rule 4.
3. Runtime verification (S5) is done where applicable, with evidence saved.
4. The review loop (S7) is clean.
5. Only allowed files changed.
6. Every instance you started is stopped and cleaned up.
7. The work and its `DONE` line are on the base branch. For serial same-branch work this is the assigned worktree branch; for task-branch work it requires the plan's authorized merge. Every `BLOCKER:`, `DECISION:`, and `TD-###` is recorded.

If any item cannot be met, the task is **not done**: log `BLOCKER:` with the unmet item and the evidence. Never report done otherwise.

## 5. Delivery summary (pull-request description or final message)

```markdown
## T-0X: <title>
Plan: <path>   Covers: AC-1, AC-2

### Changes
<2–4 lines>

### Verification
- `<task commands>` → pass
- `<gate command>` → pass | known-red only
- E2E: <what was exercised → result>
- Evidence: <paths>

### Decisions / Blockers / Debt
- DECISION: <...>
- BLOCKER: <...>
- TD-###: <...>
```

## Sources

For maintainers only. Agents: do NOT open these links; every rule is already in this skill.

1. [Harness engineering: leveraging Codex in an agent-first world](https://openai.com/index/harness-engineering/) (OpenAI, 11 Feb 2026)

To add a source: fold its lessons into the rules, then list the link here.
