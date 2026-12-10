# Agent map

Owner: Mei (@dunalduck0)

Read these artifacts before implementation:
1. `ARCHITECTURE.md` — short architecture entry point.
2. `docs/design-docs/design.md` — component boundaries, contracts, and invariants.
3. `docs/exec-plans/active/plan.md` — ordered implementation milestones and approval gate.
4. `docs/verification.md` — verification commands and positive/negative cases.

## Project constraints
- Python 3.12+; use `uv` for package, environment, and build management.
- Developers may set `UV_DEFAULT_INDEX` in their local environment. Never commit the index URL or credentials.
- Use the current worktree-assigned branch and execute milestones serially. Do not create or switch branches. Pushes, pull requests, and merges need separate explicit authorization; every merge needs human approval of its exact revision.
- Check `docs/exec-plans/active/plan.md` for current approval, milestone, and execution status; do not start implementation until the active plan is explicitly approved by the user.
- Enforce configuration parity across all three arms: `EMPTY_MODE_EVAL_AZURE_BASE_URL`, `EMPTY_MODE_EVAL_AZURE_DEPLOYMENT`, `EMPTY_MODE_EVAL_COPILOT_MODEL` (requiring `azure_deployment == copilot_model`), `EMPTY_MODE_EVAL_REASONING_EFFORT`, and `EMPTY_MODE_EVAL_CONTEXT_TIER`.
- Configure both Copilot SDK arms (`mode="empty"` and default agentic mode) against Copilot's built-in endpoint only (no BYOK LLM endpoint). Keep Azure endpoint, deployment, and credential values local; never echo or persist them in stdout, stderr, logs, errors, or committed files.
- The comparison CLI makes no live Azure or Copilot SDK call unless explicitly invoked with `--live` after offline checks pass, and prints 3-way side-by-side `response_text`, observed `tool_calls`, `elapsed_ms`, and consumed `TokenUsage` to stdout for human judgment of relevance and positive tool-use control.
- Build and evolve the enforcement harness (AST architecture linter `tools/architecture_lint.py`, positive/negative structural fixture tests in `tests/architecture/`, and CI workflow `.github/workflows/ci.yml`) before application components, and run the verification gate in `docs/verification.md` repeatedly on every subsequent milestone commit and pull request.
- Architecture documentation describes intent only. The architecture linter and structural tests must exist, pass positive and negative cases for all active rules, and run in the repository gate on every milestone and pull request before the architecture is considered enforced. See `docs/exec-plans/active/plan.md` for current execution and enforcement status.
