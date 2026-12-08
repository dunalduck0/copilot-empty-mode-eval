---
name: plan-new-repo-v2
description: Create a small-first architecture and enforcement plan for a new repository. Produces a minimal docs layout, architecture and component contracts, implementation milestones, and actionable verification. Does not implement product code, linters, or tests.
---

# Plan a New Repository (v2)

Use this skill only for the initial architecture and enforcement plan of a new repository. Keep the work small and limited to the six steps below. Do not reproduce the full product-spec, operations, or maintenance workflow of `plan-new-repo`.

## Boundaries

- Inspect the target directory first. Preserve existing files; create only missing planning artifacts.
- Ask one short, combined question only for missing decisions that materially change the first use case, runtime, domains, or external boundaries. Record reasonable defaults as assumptions.
- This skill writes documentation and a milestone plan only. Do not implement application code, linters, structural tests, or CI.
- **Markdown describes rules; it does not enforce them.** Enforcement exists only after implementation adds executable checks and runs them. Mark proposed commands as planned, never as passing.
- Prefer invariants at component boundaries and allow implementation freedom inside them. Do not impose layers or abstractions that the first use case does not need.

## Steps

### 1. Create a minimal repository map

Create this documentation structure, preserving any existing equivalents:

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

Keep `AGENTS.md` a short map to these documents. `ARCHITECTURE.md` briefly names the architecture and links to `docs/design-docs/design.md`; the detailed design lives in one place. In `docs/design-docs/design.md`, include the proposed source directory tree for implementation. Do not create product-code directories or empty placeholder files unless an implementation milestone requires them.

### 2. Design the architecture

In `docs/design-docs/design.md`, state the initial product scope and show:

- A proposed directory tree with each domain/component's responsibility.
- A Mermaid diagram of components and allowed dependency direction.
- The data flow for the first user-visible path.
- The invariants that matter: permitted and forbidden dependencies, boundary parsing, and allowed entry points for cross-cutting concerns.

Choose layers and boundaries for the actual product; the example in the source article is a pattern, not a mandatory template. Keep the diagram and prose consistent.

### 3. Define component contracts

For each boundary in `docs/design-docs/design.md`, identify its owner, callers, public interface, inputs, outputs, errors, and data/schema shape. Specify only cross-boundary behavior and types; leave private helpers and internal control flow to implementation. State which dependencies are allowed and which are not.

### 4. Plan executable enforcement

In `docs/exec-plans/active/plan.md`, order small, actionable implementation milestones with dependencies, owned paths, and objective completion criteria. Include milestones to implement:

- The designed source structure and public contract declarations; include a thin first-path implementation only when needed to exercise those boundaries.
- A custom lint or equivalent static check for architecture/dependency rules.
- Structural tests for the allowed component layout and contracts that can be checked mechanically.
- CI or the repository's required gate to run those checks.

For every invariant, name the concrete check that will enforce it. Include both a valid fixture that passes and an invalid fixture that must fail for each rule family. Require diagnostics to identify the violated rule, location, and remediation. Do not treat a design document, a planned lint, or a passing unrelated test as enforcement.

### 5. Specify actionable verification

In `docs/verification.md`, make a table mapping each architecture rule and contract to:

| Rule / contract | Positive case | Negative case | Command | Expected result |
|---|---|---|---|---|

Use exact commands and observable results. Treat this file as a stable verification specification: do not add a mutable run-status header or mark checks as planned, not run, passed, or failed. Record execution status and evidence only in the plan's `Progress` log. Verification must show both that valid structure is accepted and representative violations are rejected, with the expected diagnostic.

### 6. Review and hand off

Check that every dependency rule and contract in `docs/design-docs/design.md` maps to an implementation milestone and to positive and negative verification in `docs/verification.md`. Confirm the diagram matches the written boundaries, milestone order is executable, and no proposed check is described as already enforced.

Give the user a compact handoff:

- Files created or preserved.
- Architecture summary and key component contracts.
- Ordered milestones and dependencies.
- Planned verification commands, negative cases, and what remains unimplemented.
- Assumptions and genuine blockers.

State plainly that the architecture is **designed, not enforced** until the planned lint/structural tests are implemented, run, and included in the repository gate.
