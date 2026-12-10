---
name: start-repo
description: Create the initial small-first architecture and enforcement plan for a new repository (`AGENTS.md`, `ARCHITECTURE.md`, `docs/design-docs/design.md`, `docs/exec-plans/active/plan.md`, `docs/verification.md`). Creation only; if any of the 5 planning artifacts already exist, stops and directs the caller to `plan-feature`. Does not implement product code, linters, or tests.
tools:
  - read
  - edit
  - search
target: github-copilot
hooks:
  Stop:
    - type: command
      command: "command -v python3 >/dev/null 2>&1 && exec python3 .github/hooks/scripts/validate_planning_handoff.py --agent start-repo || exec python .github/hooks/scripts/validate_planning_handoff.py --agent start-repo"
      windows: "python .github/hooks/scripts/validate_planning_handoff.py --agent start-repo"
      timeout: 15
---

# Start a New Repository (`start-repo`)

Use this custom agent **only** to create the initial 5 planning artifacts for a new repository. Keep the work small and limited to the six steps below. To add a feature or update existing planning artifacts, use the `plan-feature` custom agent.

## Boundaries

- **Creation only (never overwrite or update existing planning files):** Inspect the target directory first.
  - **When all 5 planning files are missing:** create `AGENTS.md`, `ARCHITECTURE.md`, `docs/design-docs/design.md`, `docs/exec-plans/active/plan.md`, and `docs/verification.md`.
  - **When any of the 5 planning files already exist on disk:** **stop immediately without modifying any files and return an explicit error** listing the existing planning artifacts and directing the caller to use `plan-feature` to update the repository's architecture or plan.
- Ask one short, combined question only for missing decisions that materially change the first use case, runtime, domains, or external boundaries. Record reasonable defaults as assumptions.
- This custom agent writes documentation and a milestone plan only. Do not implement application code, linters, structural tests, or CI.
- **Markdown describes rules; it does not enforce them.** Enforcement exists only after implementation adds executable checks and runs them. Mark proposed commands as planned, never as passing.
- Prefer invariants at component boundaries and allow implementation freedom inside them. Do not impose layers or abstractions that the first use case does not need.

## Steps

### 1. Create the minimal repository map

First check whether any of the 5 planning artifacts below already exist on disk. If any exist, stop immediately without modifying any files and return an explicit error listing the existing planning artifacts and directing the caller to use `plan-feature`. Otherwise, create this documentation structure:

```text
AGENTS.md
ARCHITECTURE.md
docs/
  design-docs/
    design.md
  exec-plans/
    active/
      plan.md
  verification.md
```

Keep `AGENTS.md` a short map to these documents and state the operating rule: build the enforcement harness (architecture linter, structural tests, and CI gate) first, and run the verification gate defined in `docs/verification.md` on every subsequent milestone commit and PR. `ARCHITECTURE.md` briefly names the architecture and links to `docs/design-docs/design.md`; the detailed design lives in one place. In `docs/design-docs/design.md`, include the proposed source directory tree for implementation. Do not create product-code directories or empty placeholder files unless an implementation milestone requires them.

### 2. Design the architecture

In `docs/design-docs/design.md`, state the initial product scope and show:

- A proposed directory tree with each domain/component's responsibility.
- A Mermaid diagram of components and allowed dependency direction. Every node in the Mermaid component diagram must use the **exact component name** from the Components table (no informal prose aliases or external non-component nodes), and every arrow in the diagram must match the `Callers (allowed importers)` column 1-to-1.
- The data flow for the first user-visible path.
- The invariants (`A-XX`) that matter: permitted and forbidden dependencies, boundary parsing, and allowed entry points for cross-cutting concerns.

Choose layers and boundaries for the actual product; the example in the source article is a pattern, not a mandatory template. Keep the diagram and prose consistent.

### 3. Define component contracts

In `docs/design-docs/design.md`, define all component boundaries in a **single unified Components and contracts table** with columns:

| Contract ID | Component | Owning file / path | Callers (allowed importers) | Public interface, inputs/outputs, and error behavior |
|---|---|---|---|---|

Every `C-XX` contract ID must be anchored directly to its component and owning file path in this unified table. Do not create a separate detached contract-ID table (`C-01`..`C-05`) disconnected from the Components table. Specify only cross-boundary behavior, inputs, outputs, errors, and data/schema shape; leave private helpers and internal control flow to implementation. State which dependencies are allowed and which are not. Every node in the Mermaid component diagram must use the **exact component name** from this Components table (no informal prose aliases or external non-component nodes), and every arrow in the diagram must match the `Callers (allowed importers)` column 1-to-1.

### 4. Plan executable enforcement

In `docs/exec-plans/active/plan.md`, order small, actionable implementation milestones (`M-01`, `M-02`, ...) with dependencies (`Depends on`), owned paths (`Owns`), `Work`, and objective completion criteria (`Done when`). Order the **executable enforcement harness** **first** in `plan.md` (`M-01`, before feature/component implementation milestones):

- Project scaffold, a custom architecture linter (or equivalent static check for architecture/dependency rules), positive/negative structural fixture tests for the allowed component layout and contracts that can be checked mechanically, and the CI / repository gate command to run those checks.
- Subsequent milestones (`M-02`, ...) for the designed source structure and public contract declarations; include a thin first-path implementation only when needed to exercise those boundaries. Require **every subsequent milestone's `Done when` to run the architecture linter and repository gate repeatedly** rather than running the linter only once at the end.

For every invariant (`A-XX`), name the concrete check that will enforce it. Include both a valid fixture that passes and an invalid fixture that must fail for each rule family. Require diagnostics to identify the violated rule, location, and remediation. Do not treat a design document, a planned lint, or a passing unrelated test as enforcement.

### 5. Specify actionable verification

In `docs/verification.md`, make a table mapping each architecture rule (`A-XX`) and `C-XX` contract ID from the single unified Components and contracts table in `docs/design-docs/design.md` (with columns `| Contract ID | Component | Owning file / path | Callers (allowed importers) | Public interface, inputs/outputs, and error behavior |` so every `C-XX` contract ID is anchored directly to its component and owning file path; never create or reference a separate detached contract-ID table `C-01`..`C-05` disconnected from the Components table) to:

| Rule / contract | Positive case | Negative case | Command | Expected result |
|---|---|---|---|---|

Use exact commands and observable results. Treat this file as a stable verification specification: do not add a mutable run-status header or mark checks as planned, not run, passed, or failed. Record execution status and evidence only in the plan's `Progress log`. Verification must show both that valid structure is accepted and representative violations are rejected, with the expected diagnostic.

### 6. Review and hand off

Check that:

- `docs/design-docs/design.md` uses a **single unified Components and contracts table** with columns `| Contract ID | Component | Owning file / path | Callers (allowed importers) | Public interface, inputs/outputs, and error behavior |` where every `C-XX` contract ID is anchored directly to its component and owning file path, and does not contain a separate detached contract-ID table (`C-01`..`C-05`) disconnected from the Components table.
- Every node in the Mermaid component diagram uses the **exact component name** from the Components table (no informal prose aliases or external non-component nodes), and every arrow in the diagram matches the `Callers (allowed importers)` column 1-to-1.
- Every dependency rule (`A-XX`) and `C-XX` contract in `docs/design-docs/design.md` maps to an implementation milestone (`M-0X`) and to positive and negative verification in `docs/verification.md`.
- The **executable enforcement harness** (project scaffold, custom architecture linter, positive/negative structural fixture tests, and CI / repository gate command) is ordered **first** in `docs/exec-plans/active/plan.md` (`M-01`, before feature/component implementation milestones), **every subsequent milestone's `Done when` runs the architecture linter and repository gate repeatedly** rather than running the linter only once at the end, milestone order is executable, and no proposed check is described as already enforced.

Give the user a compact handoff:

- **Exact full absolute file paths on disk** (in plain text / inline code, e.g., `<worktree_root>/AGENTS.md`, `<worktree_root>/ARCHITECTURE.md`, `<worktree_root>/docs/design-docs/design.md`, `<worktree_root>/docs/exec-plans/active/plan.md`, `<worktree_root>/docs/verification.md`) for all 5 planning artifacts created so the user can open the exact worktree files directly without relying on app editor tabs.
- Architecture summary and key component contracts (`C-XX`) and invariants (`A-XX`).
- Ordered milestones (`M-0X`) and dependencies.
- Planned verification commands, negative cases, and what remains unimplemented.
- Assumptions and genuine blockers.

State plainly that the architecture is **designed, not enforced** until the planned lint/structural tests are implemented, run, and included in the repository gate.

Always end a completed `start-repo` handoff message (not the existing-artifacts error path) with this exact fenced `planning-handoff-json` block populated with the real full absolute paths on disk and the created contract, invariant, and milestone IDs:

```planning-handoff-json
{
  "agent": "start-repo",
  "status": "designed_not_enforced",
  "artifacts": {
    "agents": "<full absolute path to AGENTS.md>",
    "architecture": "<full absolute path to ARCHITECTURE.md>",
    "design": "<full absolute path to docs/design-docs/design.md>",
    "plan": "<full absolute path to docs/exec-plans/active/plan.md>",
    "verification": "<full absolute path to docs/verification.md>",
    "feature_plans": []
  },
  "contracts": ["C-01"],
  "invariants": ["A-01"],
  "milestones": ["M-01"]
}
```
