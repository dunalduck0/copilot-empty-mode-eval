# Closing the plan

For the final milestone (`M-0X`) of a `start-repo` / `plan-feature` custom agent plan, an integration task, or the single task of a lightweight plan. Section 1 of `SKILL.md` gives the order of these steps relative to S1–S10.

When closing, you may also update `docs/exec-plans/active/plan.md` (or the active `docs/exec-plans/active/plan-<slug>.md` referenced by `plan.md`: `Status` and `Progress log`) and `docs/design-docs/design.md` (`Status`, when all milestones and verification gates are implemented and passing).

1. Every prior milestone (`M-01`, `M-02`, ...) or task (`T-01`, ...) has a `DONE` line in `docs/exec-plans/active/plan.md`. A `BLOCKER:` is open until a later `PLANNER RESOLVED` line cites it. Any open blocker: stop and report.
2. Wire the composition root / CLI / CI files owned by the final milestone exactly as `docs/design-docs/design.md` and `docs/exec-plans/active/plan.md` specify.
3. Run the full offline repository gate defined in `docs/exec-plans/active/plan.md` (`Verification gate`) and `docs/verification.md` (`Offline repository gate`), including `tools/architecture_lint.py`, `pytest tests/architecture -q`, `pytest tests/unit -q`, `ruff`, `pyright`, package build (`uv build`), and the CLI gate command (for example `uv run <pkg> check`).
4. Verify that every `A-XX` architecture rule and `C-XX` component contract row in `docs/verification.md` has passing positive and negative checks. Do not run opt-in `--live` network calls unless the user explicitly requested them after all offline checks pass.
5. Confirm that every command in `AGENTS.md`, `ARCHITECTURE.md`, and `docs/verification.md` works as written.
6. Record the final milestone's `DONE` entry and overall verification summary in the `Progress log` of `docs/exec-plans/active/plan.md`, and update the plan's `Status` to `completed` once all milestones pass.
7. Do not push, open a pull request, or merge without explicit user authorization. A pull request is not merge approval. Any merge requires human review and explicit approval of the exact revision, plus authorization, passing required checks, and platform permission.
