# Implementation plan: Copilot SDK empty-mode evaluation

Owner: Mei (@dunalduck0)   Created: 2026-12-07   Status: approved; implementation active

## Goal

Build a Python 3.12+ CLI and importable package that compares the direct Azure Foundry Responses path with Copilot SDK `mode="empty"` against the same locally configured deployment. Measure single-call behavior, API compatibility, deterministic tool loops, input/output/cached-token usage, latency, and answer discrepancy without assuming the SDK supports any unverified capability.

## Execution policy

- Use `uv`; allow developers to set `UV_DEFAULT_INDEX` locally. Never commit the index URL, credentials, Azure endpoint, or deployment value.
- Use the current worktree-assigned branch `dunalduck0-install-repository-skills`; execute milestones serially on this shared branch, in ID order. Do not create task branches or treat local `STARTED` entries as atomic claims.
- Implementation requires explicit user approval of this draft. Local commits are permitted only after approval and required checks. Pushes, pull requests, and merges require separate explicit authorization; any merge requires human review and approval of its exact revision.
- Verify `implement-plan` is available in the implementation environment before starting. Its repository-local file exists, but availability in a future implementation environment is not yet verified.

## Milestones

### M-01: Scaffold the typed Python package and CLI

- **Depends on:** none; plan approval required.
- **Owns:** `pyproject.toml`, `uv.lock`, `.gitignore`, `src/empty_mode_eval/__init__.py`, `src/empty_mode_eval/__main__.py`, `src/empty_mode_eval/cli.py`, `src/empty_mode_eval/contracts.py`, `src/empty_mode_eval/config.py`.
- **Work:** Establish Python 3.12+, `uv`, the package entry point, typed config and C-02, and the planned commands `validate-config`, `compare`, and `report`. Confirm the chosen Copilot SDK distribution/version from package metadata; `microsoft-copilot-sdk==2.0.9` is a prior research candidate, not an assumption that its required APIs work. Ignore `run-data/`.
- **Done when:** `uv sync --locked`, `uv build`, package import, CLI help, and configuration parser tests pass. Missing configuration errors do not reveal values. The lockfile contains no private index URL or credentials.

### M-02: Implement direct and empty-mode provider adapters

- **Depends on:** M-01.
- **Owns:** `src/empty_mode_eval/providers/direct_responses.py`, `src/empty_mode_eval/providers/copilot_empty.py`, adapter unit tests.
- **Work:** Implement C-01 and C-03 in the direct `OpenAI` Responses adapter using `DefaultAzureCredential` and scope `https://ai.azure.com/.default`. Inspect the installed Copilot SDK's documented Python API and implement `mode="empty"` only through supported configuration. Pass the same locally configured target to both. Keep vendor imports inside their adapter; record unsupported configuration as a capability result, not a fallback.
- **Done when:** mocked adapter tests verify request mapping, typed response parsing, null-safe optional usage, and sanitized failures. No live Azure request is made by unit tests. The SDK's actual empty-mode configuration and deployment support are documented from inspected package/API evidence.

### M-03: Add deterministic scenarios, paired evaluation, and local records

- **Depends on:** M-02.
- **Owns:** `src/empty_mode_eval/evaluation/`, `src/empty_mode_eval/artifacts/`, scenario and comparison tests.
- **Work:** Implement C-04 and C-05. Add S-001 through S-005 from `docs/design-docs/design.md`; run matched pairs and repetitions; capture per-call and total wall time, `model_call_count`, `tool_execution_count`, available input/output/cached tokens, exact/normalized text match, sequence similarity, and first difference. Persist sanitized JSONL and summaries only under ignored `run-data/`. Do not invent dollar cost or similarity thresholds.
- **Done when:** offline tests exercise text, structured output, one tool, and a multi-step tool loop with deterministic local fixtures; absent cached-token usage is null; output contains no endpoint, deployment, or credentials.

### M-04: Enforce architecture structure mechanically

- **Depends on:** M-01 through M-03.
- **Owns:** `tools/architecture_lint.py`, `tests/architecture/`, `tests/fixtures/architecture/valid/`, `tests/fixtures/architecture/invalid/`.
- **Work:** Implement static architecture checks for A-01 and A-02 in `docs/design-docs/design.md`; M-02 owns the focused tests for A-03; M-03 owns the focused tests for A-04 and A-05. Use a valid dependency fixture that passes and separate invalid fixtures for reverse-layer imports and adapter-to-adapter/vendor leakage. Diagnostics name the rule, file/location, and remediation.
- **Done when:** A-01 and A-02 each have a passing positive case and a failing negative case; focused command `uv run pytest tests/architecture -q` passes its suite, including assertions that invalid fixtures are rejected with the expected rule. A-03, A-04, and A-05 each have positive and negative unit cases in their owning milestones.

### M-05: Wire offline checks into the repository gate

- **Depends on:** M-01 through M-04.
- **Owns:** `pyproject.toml`, `tests/`, `.github/workflows/ci.yml`.
- **Work:** Define `uv run empty-mode-eval check` to run formatting/lint, type checking, unit tests, architecture tests, and build; invoke it in CI. Keep all checks offline and credential-free.
- **Done when:** the full gate passes locally and in CI without Azure configuration; CI's negative-fixture assertions demonstrate that forbidden architecture fails the gate.

### M-06: Run explicitly opted-in live comparison and close evidence

- **Depends on:** M-05; explicit user request for live Azure calls and local credentials.
- **Owns:** `docs/verification.md`, local ignored `run-data/evidence/`.
- **Work:** After all offline checks pass, run one explicitly requested smoke comparison with `--live --repetitions 1`; use the same private target config and deterministic smoke scenario. Do not schedule or broaden live calls.
- **Done when:** sanitized evidence shows both adapter outcomes, compatibility fields, latency, available token categories, tool counts where relevant, and discrepancy diagnostics. Unsupported or unavailable SDK capabilities and provider telemetry gaps are reported as such. No sensitive target values appear in evidence.

## Verification gate

All commands below are planned and do not exist yet:

```text
uv sync --locked
uv run ruff format --check .
uv run ruff check .
uv run pyright
uv run pytest tests/unit -q
uv run pytest tests/architecture -q
uv run empty-mode-eval check
uv build
```

## Progress log

- 2026-12-08 PLANNER APPROVED — revision fec7607beae9e0ce81c3e97c0b8b2372819f5b67
- 2026-12-08 M-01 STARTED — dunalduck0-install-repository-skills
- 2026-12-08 M-01 DONE — gate: pass (M-01 acceptance checks; repository gate planned in M-05) — tests: test_load_config_parses_local_target_without_exposing_values, test_load_config_requires_both_target_values_without_echoing_them, test_load_config_rejects_non_https_endpoint_without_echoing_value, test_load_config_rejects_malformed_or_credential_bearing_endpoint, test_load_config_rejects_blank_deployment_without_echoing_value, test_load_config_rejects_nonpositive_or_nonfinite_timeout — evidence: run-data/evidence/m01-verification.txt — notes: provider runtime is not part of M-01
