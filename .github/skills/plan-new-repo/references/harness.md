# Phase 0 harness checklist

The plan MUST name the exact tool and configuration for each row. Each row becomes one or more Phase 0 tasks.

| Item | Required specification |
|---|---|
| App skeleton | Framework, entry point, the directory tree from `ARCHITECTURE.md`, health/readiness endpoint or smoke command |
| Package manager | Tool, version, lockfile committed |
| Formatter | Tool, config path, key settings |
| Linter | Tool, config path, strict ruleset; warnings = errors in CI |
| Type checker | Tool, strictest practical setting |
| Test runner | Tool, unit and integration locations, coverage tool and threshold |
| Command targets | One file (Makefile, package.json, justfile, or `scripts/`) with exact targets: `setup`, `dev`, `stop`, `health`, `build`, `format`, `lint`, `typecheck`, `test`, `test:integration`, `seed`, `logs`, `docs`, `check`. Use the shortest practical, platform-supported invocation for humans; a target may call a script. `check` runs every script in one gates directory (format check, lint, typecheck, architecture lint, doc lint, tests), so a task adds a gate by adding a file. When the rows below require them: `ui:snapshot`, `workload`, `eval` |
| Local configuration and secrets | Only when needed: the simplest repeatable human setup and update flow, using private manual entry and a reusable local secret store or access-controlled, git-ignored config; specify loading, permissions, and a non-disclosing verification. Never put secrets in chat, command arguments, shell history, logs, or committed files. Ordinary checks use fakes where possible. If no secrets are needed, explicitly state that and do not add a credential setup step. |
| Architecture lint | Tool (dependency linter or custom structural test) and the rule list matching the edges designed in P4 |
| Taste lints | Structured logging only; external data typed at the boundary; file ≤ 400 lines, tests ≤ 800 (*default*); function ≤ 60 lines (*default*); naming conventions for schemas, types, and files; no secrets in code; `TODO` must cite `TD-###`; every statically checkable rule in `RELIABILITY.md` (such as: outbound calls set a timeout) |
| Doc lint | `AGENTS.md` ≤ 120 lines; every `docs/` file is linked from an index or `AGENTS.md`, or sits in a directory that `AGENTS.md` links; each index lists every file in its directory; no broken relative links; every command and path quoted in `AGENTS.md` and `ARCHITECTURE.md` exists; `docs/generated/*` equals fresh generator output; exec plans have the required sections; `ARCHITECTURE.md` and every `docs/*.md` carry `Owner:` and `Last verified:` lines, and a date older than 90 days fails (*default*); every domain directory appears in `ARCHITECTURE.md` and `QUALITY_SCORE.md` |
| Check messages | Every custom lint or check failure states the rule, the fix, and the doc to read |
| CI | Provider, triggers; jobs = `check` + dependency audit |
| Isolated boot | One command (`dev`); port, data dir, and logs unique per worktree (inside the worktree, git-ignored); `stop` tears down the instance and deletes its data and logs |
| Logs | Structured (JSON lines) with request/trace IDs; `logs` filters by time, level, request/trace ID, and text |
| Metrics and traces | MUST when any NF criterion or `RELIABILITY.md` budget is a latency, throughput, or resource number: instrumentation, local and per-worktree; one query command per budget; an ad hoc query command for metrics and for traces (by trace ID); a `workload` command that drives each budgeted path. Otherwise SHOULD |
| Seed data | `seed` script and fixture location, for deterministic runs |
| UI observability (UI only) | Browser-automation command (`ui:snapshot`) that takes a named journey or an ad hoc route and action list: navigate, screenshot, DOM snapshot, browser console errors, failed network requests; screen recording SHOULD |
| Generated docs | Generator command (`docs`); outputs in `docs/generated/` (DB schema, API surface) |
| Dependency references | Per key dependency: source and `docs/references/<dep>-llms.txt` |
| Agent tooling | Scripts for recurring agent work (drive the app, query logs and metrics, request reviews) live in the repo and are listed in `AGENTS.md` |
| Release | Release and deploy tooling and dashboard definitions as files in the repo, when the spec includes deployment |
| Evaluation harness | MUST when an AC covers model-driven or heuristic output that a test cannot assert exactly: dataset path, scorer, pass threshold, `eval` command |
| Maintenance trigger | Scheduled job at the cadence agreed in P1 that starts a `plan-feature` maintenance run. Where a schedule cannot start an agent: a scheduled check that fails when `QUALITY_SCORE.md` `Last verified` is older than the cadence |
| Repo hygiene | `.gitignore`, `.editorconfig`, `README.md` (short, verified human quick-start that points to `AGENTS.md` and explains any required private setup and updates); pre-commit hook SHOULD |

## Ordering

- The first task is the scaffold. It owns the command-target file, the package manifest, and the lockfile; it declares every target and installs every tool in the plan's Stack table. Later Phase 0 tasks add scripts and gate files without editing those three.
- The doc lint task is the last Phase 0 task.
- The plan skeleton in `plan-format.md` shows the wave order.
