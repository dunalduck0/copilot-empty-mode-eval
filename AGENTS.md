# Agent map

Owner: Mei (@dunalduck0)

Read these artifacts before implementation:
1. `ARCHITECTURE.md` — short architecture entry point.
2. `docs/design-docs/design.md` — component boundaries, contracts, and invariants.
3. `docs/exec-plans/active/plan.md` — ordered implementation milestones and approval gate.
4. `docs/verification.md` — planned commands and positive/negative cases.

## Project constraints
- Python 3.12+; use `uv` for package, environment, and build management.
- Developers may set `UV_DEFAULT_INDEX` in their local environment. Never commit the index URL or credentials.
- Use the current worktree-assigned branch and execute milestones serially. Do not create or switch branches. Pushes, pull requests, and merges need separate explicit authorization; every merge needs human approval of its exact revision.
- The plan is a draft. Do not implement until the user explicitly approves it.
- Keep Azure endpoint and deployment configuration local; never persist either value or credentials in logs, JSONL, or committed files.
- The one-off experiment makes no live Azure call unless explicitly invoked with the documented live option after offline checks pass.
- Architecture documentation describes intent only. The architecture linter and structural tests must exist, pass positive and negative cases, and run in the repository gate before the architecture is considered enforced.
