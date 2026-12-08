# Closing the plan

For the integration task, or the single task of a lightweight plan. Section 1 of `SKILL.md` gives the order of these steps relative to S1–S10.

When closing, you may also change: the plan's Outcome, Status, and location; the `Plan:` line of the spec and design doc; the spec's row in `docs/product-specs/index.md`; `docs/QUALITY_SCORE.md`; regenerated files under `docs/generated/`.

1. Every other task has a `DONE` line on the base branch. A `BLOCKER:` is open until a later `PLANNER RESOLVED` line cites it. Any open blocker: stop and report.
2. Wire the shared files exactly as the plan specifies.
3. In a fresh environment: install, then the gate command passes.
4. Boot the app in isolation (when the plan gives a run command); exercise **every** AC end to end; measure every NF; save the evidence.
5. Regenerate generated docs with the repo's docs command, if it has one. Confirm that every command in `AGENTS.md` works as written. The doc lint passes, if the repo has one.
6. Update `docs/QUALITY_SCORE.md` for the areas the plan touched.
7. Write the plan's Outcome (what shipped, evidence, follow-up `TD-###`); set Status: completed; move the plan to `docs/exec-plans/completed/`; update the `Plan:` line in the spec and design doc, and the spec's row in `docs/product-specs/index.md`.
8. If the base branch is not the default branch, open a pull request only when explicitly authorized; otherwise report that as a remaining action. A pull request is not merge approval. Any merge requires human review and explicit approval of the exact revision, plus authorization, passing required checks, and platform permission. If `AGENTS.md` allows agents to merge into the default branch, the planner may do so only after those conditions are met. Otherwise stop: that merge is a human-only step.
