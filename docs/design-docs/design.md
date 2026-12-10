# Empty-mode vs. direct Azure deployment 1-round evaluation design

Owner: Mei (@dunalduck0)   Status: proposed, not implemented

## Purpose and scope

Determine whether the Microsoft Copilot SDK configured with `mode="empty"` using Copilot's **built-in endpoint** (no BYOK LLM endpoint) can replace **one round of a direct Azure LLM deployment API call** (`OpenAI` Responses API authenticated with `DefaultAzureCredential` and scope `https://ai.azure.com/.default`).

The Python 3.12+ CLI and importable package compare two 1-round execution arms:

1. **Direct Azure LLM deployment (`providers.direct_responses`):** Calls `client.responses.create(...)` on the `OpenAI` client configured with `EMPTY_MODE_EVAL_AZURE_BASE_URL` and `get_bearer_token_provider(DefaultAzureCredential(), "https://ai.azure.com/.default")`.
2. **Copilot SDK `mode="empty"` on Copilot's built-in endpoint (`providers.copilot_empty`):** Runs one turn through `CopilotClient(mode="empty")` with `github.use_logged_in_user=True`, `github.capi.enabled=True`, **no** `inference.providers` BYOK configuration, an empty `ToolSet()` with `0` tools, and the session-level `system_message={"mode": "replace", ...}` option. There is no separate "replace" client mode: `CopilotClient(mode="empty")` strips tools, skills, hooks, memory, and workspace context, but by itself still keeps ~1,535 tokens of Copilot's default system prompt; passing the session-level `system_message` replacement option inside `mode="empty"` replaces that default system prompt with the caller's prompt, reducing system-prompt overhead from ~1,535 tokens to `0`.

### Required parity across both arms

- **Model name parity (`EMPTY_MODE_EVAL_AZURE_DEPLOYMENT == EMPTY_MODE_EVAL_COPILOT_MODEL`):** Both environment variables are required and `load_config()` enforces exact string equality (for example, `gpt-5.6-luna`) so both arms target the same model identifier.
- **Reasoning effort parity (`EMPTY_MODE_EVAL_REASONING_EFFORT`):** Required literal (`none | minimal | low | medium | high | xhigh`) passed to both `DirectResponsesProvider` (`reasoning={"effort": ...}`) and `CopilotEmptyProvider` (`reasoning_effort=...`).
- **Context window parity (`EMPTY_MODE_EVAL_CONTEXT_TIER`):** Required literal (`default | long_context`). **Direct Azure Responses (`client.responses.create`) cannot specify or override context length per API call** — its context window is fixed by the Azure deployment configuration (and context length must never be conflated with `max_output_tokens`). **Copilot SDK (`providers.copilot_empty`)** selects the built-in endpoint's context window via `context_tier` (`default` vs. `long_context`).

### Outputs and human relevance evaluation

For each requested repetition, `empty-mode-eval compare` prints the side-by-side results of both providers directly to stdout:

- Full `response_text` from each provider so a **human** can judge output relevance directly (no automated string-matching metrics or pass/fail thresholds).
- Per-call wall-clock latency (`elapsed_ms`, measured via `time.perf_counter()`).
- Actual consumed `TokenUsage` (`input_tokens`, `output_tokens`, `cached_tokens`, and `reasoning_tokens`, each `int | None`, remaining `None` when omitted by a provider and never coerced to `0`).

There is no scenario suite, tool-loop harness, or local result-storage component.

## Proposed source layout

```text
src/empty_mode_eval/
  __init__.py                  # package version export
  __main__.py                  # python -m empty_mode_eval entry point delegating to cli.main
  contracts.py                 # typed 1-round request, result, consumed TokenUsage, and Provider protocol
  config.py                    # typed parsing and parity validation of local environment variables
  providers/
    __init__.py
    direct_responses.py        # 1-round OpenAI Responses API + DefaultAzureCredential adapter
    copilot_empty.py           # 1-round Copilot SDK mode="empty" built-in endpoint adapter
  cli.py                       # argument parsing, composition root, and side-by-side stdout printer
tools/
  architecture_lint.py         # AST-based import-direction and vendor-isolation linter
tests/
  unit/
    test_contracts.py
    test_config.py
    test_direct_responses.py
    test_copilot_empty.py
    test_cli.py
  architecture/
    test_architecture.py
  fixtures/architecture/
    valid/
    invalid/
```

`pyproject.toml`, `uv.lock`, `.gitignore`, and `.github/workflows/ci.yml` are created by the implementation milestones in `docs/exec-plans/active/plan.md`.

## Component diagram

```mermaid
flowchart LR
  cli["cli"] --> config["config"]
  cli["cli"] --> contracts["contracts"]
  cli["cli"] --> direct["providers.direct_responses"]
  cli["cli"] --> empty["providers.copilot_empty"]
  config["config"] --> contracts["contracts"]
  direct["providers.direct_responses"] --> config["config"]
  direct["providers.direct_responses"] --> contracts["contracts"]
  empty["providers.copilot_empty"] --> config["config"]
  empty["providers.copilot_empty"] --> contracts["contracts"]
```

Every node in the diagram above uses the exact `Component` name from the unified table below, and every directed edge (`caller --> callee`) matches the `Callers (allowed importers)` column 1-to-1.

## Data flow for the first user-visible path

1. A developer invokes `uv run empty-mode-eval validate-config` or `uv run empty-mode-eval compare [--prompt TEXT] [--system-prompt TEXT] [--repetitions N] --live`.
2. `cli` parses command-line arguments. For `compare`, if `--live` is omitted, `cli` exits immediately with status code `2` before loading credentials or constructing provider clients.
3. `cli` calls `config.load_config()`, which reads `EMPTY_MODE_EVAL_AZURE_BASE_URL`, `EMPTY_MODE_EVAL_AZURE_DEPLOYMENT`, `EMPTY_MODE_EVAL_COPILOT_MODEL`, `EMPTY_MODE_EVAL_REASONING_EFFORT`, `EMPTY_MODE_EVAL_CONTEXT_TIER`, and optional `EMPTY_MODE_EVAL_TIMEOUT_SECONDS`, verifies `azure_deployment == copilot_model`, and returns an immutable `RuntimeConfig` with `azure_base_url` and `azure_deployment` hidden from `repr()`.
4. `cli` instantiates `DirectResponsesProvider(config)` and `CopilotEmptyProvider(config)` and builds a single-round `ExecutionRequest(prompt, system_prompt, reasoning_effort=config.reasoning_effort, context_tier=config.context_tier)`.
5. For each repetition `1..N`, `cli` executes `DirectResponsesProvider.execute(request)` and `CopilotEmptyProvider.execute(request)` sequentially:
   - `providers.direct_responses` sends one `client.responses.create(...)` call to the Azure deployment using `DefaultAzureCredential` (`https://ai.azure.com/.default`), passing `model=config.azure_deployment`, `input=request.prompt`, `instructions=request.system_prompt`, and `reasoning={"effort": request.reasoning_effort}` (with no context-length parameter because the Azure deployment fixes the context window).
   - `providers.copilot_empty` runs one turn on Copilot's built-in endpoint using `CopilotClient(mode="empty")` (`github.use_logged_in_user=True`, `github.capi.enabled=True`, no `inference.providers` BYOK, empty `ToolSet()` with `0` tools, session-level `system_message={"mode": "replace", ...}` inside `mode="empty"` to replace Copilot's ~1,535-token default system prompt with the caller's prompt, `model=config.copilot_model`, `reasoning_effort=request.reasoning_effort`, and `context_tier=request.context_tier`).
6. Each adapter returns an `ExecutionResult` containing `provider_name`, `model`, `response_text`, `finish_reason`, monotonic `elapsed_ms`, and consumed `TokenUsage(input_tokens, output_tokens, cached_tokens, reasoning_tokens)`.
7. `cli` renders a side-by-side human-readable report on stdout showing the model, reasoning effort, context tier, per-provider `elapsed_ms`, consumed `TokenUsage` fields (`null` when unreported), and each provider's `response_text`.

## Components and contracts

| Contract ID | Component | Owning file / path | Callers (allowed importers) | Public interface, inputs/outputs, and error behavior |
|---|---|---|---|---|
| `C-01` | `contracts` | `src/empty_mode_eval/contracts.py` | `config`, `providers.direct_responses`, `providers.copilot_empty`, `cli` | Defines `ReasoningEffort = Literal["none", "minimal", "low", "medium", "high", "xhigh"]`; `ContextTier = Literal["default", "long_context"]`; frozen `ExecutionRequest(prompt: str, system_prompt: str \| None, reasoning_effort: ReasoningEffort, context_tier: ContextTier)`; frozen `TokenUsage(input_tokens: int \| None = None, output_tokens: int \| None = None, cached_tokens: int \| None = None, reasoning_tokens: int \| None = None)` holding **only** actual consumed tokens (`None` when omitted by a provider, never coerced to `0`, raising `ValueError` on negative or `bool` values); frozen `ExecutionResult(provider_name: str, model: str, response_text: str, finish_reason: str \| None, usage: TokenUsage, elapsed_ms: float)` validating non-blank `provider_name`/`model` and finite `elapsed_ms >= 0`; `ProviderError(Exception)`; and `Provider(Protocol)` with `execute(request: ExecutionRequest) -> ExecutionResult`. |
| `C-02` | `config` | `src/empty_mode_eval/config.py` | `providers.direct_responses`, `providers.copilot_empty`, `cli` | Defines `ConfigurationError(ValueError)`, frozen `RuntimeConfig(azure_base_url: str, azure_deployment: str, copilot_model: str, reasoning_effort: ReasoningEffort, context_tier: ContextTier, timeout_seconds: float)` with `azure_base_url` and `azure_deployment` marked `repr=False`, and `load_config(env: Mapping[str, str] \| None = None) -> RuntimeConfig`. Requires `EMPTY_MODE_EVAL_AZURE_BASE_URL` (strict HTTPS URL with hostname and no credentials, query, or fragment), `EMPTY_MODE_EVAL_AZURE_DEPLOYMENT`, `EMPTY_MODE_EVAL_COPILOT_MODEL` (enforcing `azure_deployment == copilot_model`), `EMPTY_MODE_EVAL_REASONING_EFFORT` (`ReasoningEffort`), and `EMPTY_MODE_EVAL_CONTEXT_TIER` (`ContextTier`), plus optional positive finite `EMPTY_MODE_EVAL_TIMEOUT_SECONDS` (default `120.0`). Raises `ConfigurationError` naming only variable names and expected constraints, never echoing raw secret or endpoint/deployment values. |
| `C-03` | `providers.direct_responses` | `src/empty_mode_eval/providers/direct_responses.py` | `cli` | Defines `DirectResponsesProvider(config: RuntimeConfig)` implementing `Provider.execute(request: ExecutionRequest) -> ExecutionResult`. Authenticates via `DefaultAzureCredential` and `get_bearer_token_provider(..., "https://ai.azure.com/.default")` and executes one `OpenAI.responses.create` call with `model=config.azure_deployment`, `input=request.prompt`, `instructions=request.system_prompt`, and `reasoning={"effort": request.reasoning_effort}`. Does not send any context-length parameter because Direct Azure Responses uses a deployment-fixed context window. Measures `elapsed_ms` with `time.perf_counter()`, extracts `response_text`, `finish_reason`, and consumed `TokenUsage` (`input_tokens`, `output_tokens`, `cached_tokens`, `reasoning_tokens`), and raises sanitized `ProviderError` on transport, auth, or schema failure without exposing `azure_base_url`, `azure_deployment`, or tokens. |
| `C-04` | `providers.copilot_empty` | `src/empty_mode_eval/providers/copilot_empty.py` | `cli` | Defines `CopilotEmptyProvider(config: RuntimeConfig)` implementing `Provider.execute(request: ExecutionRequest) -> ExecutionResult`. Executes one round via `CopilotClient(mode="empty")` on Copilot's built-in endpoint (`github.use_logged_in_user=True`, `github.capi.enabled=True`, **no** `inference.providers` BYOK configuration, empty `ToolSet()` with `0` tools, session-level `system_message={"mode": "replace", ...}` inside `mode="empty"` to replace Copilot's ~1,535-token default system prompt with the caller's prompt, `model=config.copilot_model`, `reasoning_effort=request.reasoning_effort`, and `context_tier=request.context_tier`). Measures `elapsed_ms` with `time.perf_counter()`, extracts `response_text`, `finish_reason`, and consumed `TokenUsage` (`input_tokens`, `output_tokens`, `cached_tokens`, `reasoning_tokens`), and raises sanitized `ProviderError` on SDK, auth, or response failure without falling back to `DirectResponsesProvider` or BYOK. |
| `C-05` | `cli` | `src/empty_mode_eval/cli.py` | none (`__main__.py` entrypoint only) | Defines `build_parser() -> argparse.ArgumentParser` and `main(argv: Sequence[str] \| None = None) -> int` for `empty-mode-eval`. Provides subcommands `validate-config`, `compare [--prompt TEXT] [--system-prompt TEXT] [--repetitions N] [--live]`, and `check`. `compare` requires `--live` before invoking providers, validates `--repetitions >= 1` and non-blank `--prompt` (using a deterministic default 1-round prompt when `--prompt` is omitted), calls `DirectResponsesProvider` and `CopilotEmptyProvider` directly for each repetition, and prints side-by-side `response_text`, `elapsed_ms`, and `TokenUsage` to stdout for human relevance review. |

## Dependency rules and invariants

| Rule | Invariant | Planned enforcement check |
|---|---|---|
| `A-01` | **Component dependency direction:** Only the five declared components (`contracts`, `config`, `providers.direct_responses`, `providers.copilot_empty`, `cli`) exist under `src/empty_mode_eval/`. Internal imports must match the unified table's `Callers (allowed importers)` column (`contracts` imports no internal module; `config` imports only `contracts`; each provider imports only `contracts` and `config`; `cli` imports `contracts`, `config`, and the two providers; only `__main__.py` imports `cli`). | `tools/architecture_lint.py` and `tests/architecture/test_architecture.py` (with valid and invalid fixture trees under `tests/fixtures/architecture/`). |
| `A-02` | **Provider and vendor SDK isolation:** `providers.direct_responses` and `providers.copilot_empty` never import one another. `openai` and `azure.identity` imports are confined to `src/empty_mode_eval/providers/direct_responses.py`; Copilot SDK imports are confined to `src/empty_mode_eval/providers/copilot_empty.py`. | `tools/architecture_lint.py` and `tests/architecture/test_architecture.py` (with valid and invalid vendor-leak/cross-adapter fixtures). |
| `A-03` | **Parity and built-in endpoint invariants:** `load_config()` requires `EMPTY_MODE_EVAL_AZURE_BASE_URL`, `EMPTY_MODE_EVAL_AZURE_DEPLOYMENT`, `EMPTY_MODE_EVAL_COPILOT_MODEL`, `EMPTY_MODE_EVAL_REASONING_EFFORT`, and `EMPTY_MODE_EVAL_CONTEXT_TIER`, and rejects `azure_deployment != copilot_model`. `providers.copilot_empty` targets Copilot's built-in endpoint via `CopilotClient(mode="empty")` (`github.use_logged_in_user=True`, `github.capi.enabled=True`, empty `ToolSet()`, session-level `system_message={"mode": "replace", ...}` inside `mode="empty"` to replace Copilot's ~1,535-token default system prompt, `context_tier=request.context_tier`) and never configures `inference.providers` (no BYOK). `providers.direct_responses` relies on the Azure deployment's fixed context window and never passes context-length overrides or conflates context length with `max_output_tokens`. | Unit tests in `tests/unit/test_config.py`, `tests/unit/test_direct_responses.py`, and `tests/unit/test_copilot_empty.py`. |
| `A-04` | **Strict consumed-only `TokenUsage` and boundary parsing:** `TokenUsage` contains only actual consumed tokens (`input_tokens`, `output_tokens`, `cached_tokens`, `reasoning_tokens`), never configuration or limit fields. Missing telemetry fields remain `None` (never coerced to `0`), and negative, boolean, or malformed token counts raise typed errors (`ValueError` / `ProviderError`). | Unit tests in `tests/unit/test_contracts.py`, `tests/unit/test_direct_responses.py`, and `tests/unit/test_copilot_empty.py`. |
| `A-05` | **Redaction and opt-in `--live` execution:** `EMPTY_MODE_EVAL_AZURE_BASE_URL`, `EMPTY_MODE_EVAL_AZURE_DEPLOYMENT`, and credential material never appear in `repr(RuntimeConfig)`, `ConfigurationError`, `ProviderError`, or stdout output. `empty-mode-eval compare` performs zero live network or SDK calls unless `--live` is explicitly passed. | Unit tests in `tests/unit/test_config.py`, `tests/unit/test_direct_responses.py`, `tests/unit/test_copilot_empty.py`, and `tests/unit/test_cli.py`. |

All checks above are planned (`tools/architecture_lint.py`, `tests/architecture/test_architecture.py`, and `.github/workflows/ci.yml` are built first in `M-01`) and must run repeatedly on every milestone (`M-01` through `M-04`), every pull request, and in the repository gate (`uv run empty-mode-eval check`). `design.md` describes intent only and is not enforcement.

## Configuration and local environment handling

Read target and parity settings exclusively from environment variables parsed by `config.load_config()`:

- `EMPTY_MODE_EVAL_AZURE_BASE_URL` (required): HTTPS base URL for the direct Azure deployment.
- `EMPTY_MODE_EVAL_AZURE_DEPLOYMENT` (required): Azure deployment model name.
- `EMPTY_MODE_EVAL_COPILOT_MODEL` (required): Copilot SDK model name; must equal `EMPTY_MODE_EVAL_AZURE_DEPLOYMENT`.
- `EMPTY_MODE_EVAL_REASONING_EFFORT` (required): `none | minimal | low | medium | high | xhigh`.
- `EMPTY_MODE_EVAL_CONTEXT_TIER` (required): `default | long_context`.
- `EMPTY_MODE_EVAL_TIMEOUT_SECONDS` (optional, default `120`): positive finite timeout in seconds.

Use `DefaultAzureCredential` with scope `https://ai.azure.com/.default` for the direct Azure arm and Copilot's logged-in user authentication for the built-in Copilot SDK arm; never accept static bearer tokens in configuration. Developers may set `UV_DEFAULT_INDEX` in their local environment to resolve packages, without committing the index URL or credentials to `pyproject.toml`, `uv.lock`, or CI workflows.
