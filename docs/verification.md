# Verification specification

This document specifies verification commands, positive and negative cases, and observable outcomes for the architecture rules (`A-01`..`A-05`) and component contracts (`C-01`..`C-05`) defined in the unified Components and contracts table of `docs/design-docs/design.md`. Execution status and evidence belong only in the `Progress log` of `docs/exec-plans/active/plan.md`.

## Architecture and contract checks

| Rule / contract | Positive case | Negative case | Command | Expected result |
|---|---|---|---|---|
| `A-01` component dependency direction | The five components (`contracts`, `config`, `providers.direct_responses`, `providers.copilot_empty`, `cli`) and `tests/fixtures/architecture/valid/` import only allowed targets matching `Callers (allowed importers)` | Invalid fixtures under `tests/fixtures/architecture/invalid/` introduce a reverse-layer import (e.g., `contracts` importing `config` or `config` importing `cli`) or an undeclared subpackage under `src/empty_mode_eval/` | `uv run pytest tests/architecture -q` | Valid tree and valid fixture pass; each invalid fixture fails with diagnostic naming `A-01`, file/line location, and remediation |
| `A-02` provider and vendor SDK isolation | `providers.direct_responses` imports `openai`/`azure.identity` only; `providers.copilot_empty` imports the Copilot SDK only; neither imports the other | Invalid fixtures under `tests/fixtures/architecture/invalid/` import `providers.copilot_empty` from `providers.direct_responses` (or vice versa) or import `openai`, `azure.identity`, or Copilot SDK modules from `contracts`, `config`, or `cli` | `uv run pytest tests/architecture -q` | Valid tree and valid fixture pass; each invalid fixture fails with diagnostic naming `A-02`, file/line location, and remediation |
| `A-03` parity and built-in endpoint invariants | `load_config()` accepts matching `EMPTY_MODE_EVAL_AZURE_DEPLOYMENT == EMPTY_MODE_EVAL_COPILOT_MODEL` with valid `EMPTY_MODE_EVAL_REASONING_EFFORT` and `EMPTY_MODE_EVAL_CONTEXT_TIER`; `CopilotEmptyProvider` configures `mode="empty"` on Copilot's built-in endpoint (`github.use_logged_in_user=True`, `github.capi.enabled=True`, empty `ToolSet()`, `system_message={"mode": "replace", ...}`, `context_tier=request.context_tier`) without `inference.providers`; `DirectResponsesProvider` passes no context-length override | `EMPTY_MODE_EVAL_AZURE_DEPLOYMENT != EMPTY_MODE_EVAL_COPILOT_MODEL`, invalid `reasoning_effort`/`context_tier`, or any BYOK `inference.providers` configuration | `uv run pytest tests/unit -q` | Valid parity and built-in endpoint configurations pass; mismatched model names or invalid enum values raise `ConfigurationError`, and adapter tests assert absence of BYOK `inference.providers` and direct-Azure context-length parameters |
| `A-04` strict consumed-only `TokenUsage` and boundary parsing | Adapter boundary parsers populate `TokenUsage(input_tokens, output_tokens, cached_tokens, reasoning_tokens)` from reported usage and preserve `None` for omitted fields | Omitted token fields coerced to `0`, negative or `bool` token values passed to `TokenUsage`, or malformed required response fields returned by a provider | `uv run pytest tests/unit -q` | Consumed counts and `None` fields round-trip accurately; negative or `bool` counts raise `ValueError` and malformed responses raise `ProviderError` |
| `A-05` redaction and opt-in `--live` execution | `repr(RuntimeConfig)`, `ConfigurationError`, `ProviderError`, and stdout comparison output omit `EMPTY_MODE_EVAL_AZURE_BASE_URL`, `EMPTY_MODE_EVAL_AZURE_DEPLOYMENT` secret markers, and tokens; `compare --live` runs only when `--live` is passed | Missing/invalid config or provider failure containing a synthetic endpoint URL, deployment secret marker, or bearer token, or invoking `empty-mode-eval compare` without `--live` | `uv run pytest tests/unit -q` | Redaction assertions confirm zero secret markers in `repr`, exception text, and stdout/stderr; `compare` without `--live` exits with code `2` and invokes neither provider |
| `C-01` `contracts` (`src/empty_mode_eval/contracts.py`) | Valid `ExecutionRequest`, `TokenUsage`, and `ExecutionResult` instances construct immutably and satisfy the `Provider` protocol | Blank `prompt`, blank `provider_name`/`model`, negative or non-finite `elapsed_ms`, or negative/`bool` token counts in `TokenUsage` | `uv run pytest tests/unit/test_contracts.py -q` | Valid dataclasses construct and freeze fields; invalid inputs raise `ValueError` |
| `C-02` `config` (`src/empty_mode_eval/config.py`) | Complete valid environment map parses into `RuntimeConfig` with `azure_deployment == copilot_model`, valid `reasoning_effort`, valid `context_tier`, and positive finite `timeout_seconds` | Missing required variable, non-HTTPS or credential/query/fragment-bearing `EMPTY_MODE_EVAL_AZURE_BASE_URL`, `azure_deployment != copilot_model`, unsupported `reasoning_effort` or `context_tier`, or non-positive/non-finite timeout | `uv run pytest tests/unit/test_config.py -q` | Valid config returns `RuntimeConfig`; every invalid case raises `ConfigurationError` without echoing raw values |
| `C-03` `providers.direct_responses` (`src/empty_mode_eval/providers/direct_responses.py`) | Mocked `OpenAI` Responses API + `DefaultAzureCredential` (`https://ai.azure.com/.default`) call maps `ExecutionRequest` (`model`, `input`, `instructions`, `reasoning={"effort": ...}`) to `ExecutionResult` with monotonic `elapsed_ms` and consumed `TokenUsage` | Transport/auth exception, empty/missing response output, or malformed usage payload from the Responses API | `uv run pytest tests/unit/test_direct_responses.py -q` | Valid mocked call returns `ExecutionResult` with no context-length override sent; failures raise sanitized `ProviderError` |
| `C-04` `providers.copilot_empty` (`src/empty_mode_eval/providers/copilot_empty.py`) | Mocked Copilot SDK `mode="empty"` built-in endpoint session (`github.use_logged_in_user=True`, `github.capi.enabled=True`, no `inference.providers`, empty `ToolSet()`, `system_message={"mode": "replace", ...}`, `model`, `reasoning_effort`, `context_tier`) returns `ExecutionResult` with monotonic `elapsed_ms` and consumed `TokenUsage` | SDK session/auth error, missing assistant response, or malformed usage telemetry | `uv run pytest tests/unit/test_copilot_empty.py -q` | Valid mocked call returns `ExecutionResult` using built-in endpoint config only; failures raise sanitized `ProviderError` without fallback |
| `C-05` `cli` (`src/empty_mode_eval/cli.py`) | `validate-config` returns `0` on valid config; `compare --live --repetitions 1` calls both providers and prints side-by-side `response_text`, `elapsed_ms`, and `TokenUsage` (`input_tokens`, `output_tokens`, `cached_tokens`, `reasoning_tokens`) to stdout; `check` runs the repository verification commands | `compare` without `--live`, `--repetitions 0`, blank `--prompt`, or `ConfigurationError` / `ProviderError` during execution | `uv run pytest tests/unit/test_cli.py -q` | Valid commands return `0` and print expected side-by-side stdout sections; invalid flags or errors exit non-zero with redacted error output |

The structural suite (`tools/architecture_lint.py` and `tests/architecture/test_architecture.py`) is implemented first in `M-01` and run repeatedly on every milestone (`M-01`..`M-04`) and every pull request in `.github/workflows/ci.yml`. It must prove that invalid fixtures are rejected; running a linter only against valid files is insufficient. Every architecture diagnostic must report the violated rule ID (`A-01` or `A-02`), file/line location, and remediation.

## Offline repository gate

```text
uv sync --locked
uv run ruff format --check .
uv run ruff check .
uv run pyright
uv run python tools/architecture_lint.py
uv run pytest tests/architecture -q
uv run pytest tests/unit -q
uv run empty-mode-eval check
uv build
```

Expected: all commands exit `0` offline without Azure credentials, Copilot login state, or network access, and run repeatedly on every milestone and pull request.

## Opt-in live 1-round comparison

Live execution is never run automatically and is permitted only after the offline repository gate passes and the user explicitly requests a live comparison. Configure `EMPTY_MODE_EVAL_AZURE_BASE_URL`, `EMPTY_MODE_EVAL_AZURE_DEPLOYMENT`, `EMPTY_MODE_EVAL_COPILOT_MODEL` (matching `EMPTY_MODE_EVAL_AZURE_DEPLOYMENT`), `EMPTY_MODE_EVAL_REASONING_EFFORT`, and `EMPTY_MODE_EVAL_CONTEXT_TIER` in the local environment:

```text
uv run empty-mode-eval validate-config
uv run empty-mode-eval compare --live --repetitions 1
```

Expected: `validate-config` exits `0` without network calls, and `compare --live --repetitions 1` executes exactly one round against `DirectResponsesProvider` and one round against `CopilotEmptyProvider`, printing side-by-side `response_text`, `elapsed_ms`, and consumed `TokenUsage` (`input_tokens`, `output_tokens`, `cached_tokens`, `reasoning_tokens`) to stdout for human judgment of output relevance.
