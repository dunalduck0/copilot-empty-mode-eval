# Empty-mode vs. direct Azure deployment vs. Copilot default mode evaluation design

Owner: Mei (@dunalduck0)   Status: M-01..M-07 implemented and enforced; M-08 C-06/A-05 CLI update designed, not yet enforced

## Purpose and scope

Determine whether the Microsoft Copilot SDK configured with `mode="empty"` using Copilot's **built-in endpoint** (no BYOK LLM endpoint) can replace **one round of a direct Azure LLM deployment API call** (`OpenAI` Responses API authenticated with `DefaultAzureCredential` and scope `https://ai.azure.com/.default`), while including **Copilot SDK default agentic mode** on Copilot's built-in endpoint as a **positive tool-use control** demonstrating that default mode invokes built-in tools while `mode="empty"` blocks them.

The Python 3.12+ CLI and importable package compare three execution arms:

1. **Direct Azure LLM deployment (`providers.direct_responses`):** Calls `client.responses.create(...)` for one round on the `OpenAI` client configured with `EMPTY_MODE_EVAL_AZURE_BASE_URL` and `get_bearer_token_provider(DefaultAzureCredential(), "https://ai.azure.com/.default")`, with no tools attached.
2. **Copilot SDK `mode="empty"` on Copilot's built-in endpoint (`providers.copilot_empty`):** Runs one turn through `CopilotClient(mode="empty")` with `github.use_logged_in_user=True`, `github.capi.enabled=True`, **no** `inference.providers` BYOK configuration, an empty `ToolSet()` with `0` tools, and the session-level `system_message={"mode": "replace", ...}` option. `CopilotClient(mode="empty")` strips tools, skills, hooks, memory, and workspace context while keeping ~1,535 tokens of Copilot's default system prompt; passing `system_message={"mode": "replace", ...}` replaces that default system prompt with the caller's prompt (`0` extra system tokens) and blocks built-in tool use.
3. **Copilot SDK default mode on Copilot's built-in endpoint (`providers.copilot_default`):** Positive tool-use control running one user-prompt turn through the Microsoft Copilot SDK in Copilot's default agentic mode (omitting `mode="empty"`), with Copilot's default built-in tools (not passing an empty `ToolSet()`), Copilot's default system prompt (never passing `system_message={"mode": "replace", ...}`), `github.use_logged_in_user=True`, `github.capi.enabled=True`, and **no** `inference.providers` BYOK configuration.

### Required parity across all three arms

- **Model name parity (`EMPTY_MODE_EVAL_AZURE_DEPLOYMENT == EMPTY_MODE_EVAL_COPILOT_MODEL`):** Both environment variables are required and `load_config()` enforces exact string equality (for example, `gpt-5.6-luna`) so `DirectResponsesProvider`, `CopilotEmptyProvider`, and `CopilotDefaultProvider` target the exact same matched model identifier.
- **Reasoning effort parity (`EMPTY_MODE_EVAL_REASONING_EFFORT`):** Required literal (`none | minimal | low | medium | high | xhigh`) passed to `DirectResponsesProvider` (`reasoning={"effort": ...}`), `CopilotEmptyProvider` (`reasoning_effort=...`), and `CopilotDefaultProvider` (`reasoning_effort=...`).
- **Context window parity (`EMPTY_MODE_EVAL_CONTEXT_TIER`):** Required literal (`default | long_context`). **Direct Azure Responses (`client.responses.create`) cannot specify or override context length per API call** — its context window is fixed by the Azure deployment configuration (and context length must never be conflated with `max_output_tokens`). **Both Copilot SDK arms (`providers.copilot_empty` and `providers.copilot_default`)** select the built-in endpoint's context window via `context_tier` (`default` vs. `long_context`).

### Recorded defaults and assumptions

- **Default system prompt handling in `providers.copilot_default`:** When `request.system_prompt` is `None` (the CLI default), `providers.copilot_default` omits `system_message` so Copilot uses its unmodified default system prompt. When a caller explicitly provides `--system-prompt`, `providers.copilot_default` passes `system_message={"mode": "append", "content": request.system_prompt}` (never `"replace"`) so Copilot's default system prompt remains intact.
- **Tool-use observability (`ExecutionResult.tool_calls`):** `ExecutionResult` includes an immutable `tool_calls: tuple[str, ...] = ()` recording the ordered names of tool calls observed during execution. `DirectResponsesProvider` always returns `()` (no tools); `CopilotEmptyProvider` records observed SDK tool-call events (expected `()`, proving `mode="empty"` blocks built-in tools); `CopilotDefaultProvider` records observed SDK built-in tool-call names across the turn (proving default mode uses built-in tools).
- **Default comparison prompt:** When `--prompt` is omitted on `empty-mode-eval compare`, `cli` uses a deterministic, read-only local-workspace prompt (overridable via `--prompt`) so default invocations immediately exercise the positive tool-use control without mutating files.

### Outputs and human relevance evaluation

For each requested repetition, `empty-mode-eval compare` prints the 3-way side-by-side results of all three providers directly to stdout:

- Full `response_text` from each provider so a **human** can judge output relevance directly (no automated string-matching metrics or pass/fail thresholds).
- Observed `tool_calls` (count and ordered tool names) for each provider so a **human** can directly verify that `providers.copilot_default` invokes built-in tools while `providers.copilot_empty` and `providers.direct_responses` invoke none.
- Per-call wall-clock latency (`elapsed_ms`, measured via `time.perf_counter()`).
- Actual consumed `TokenUsage` (`input_tokens`, `output_tokens`, `cached_tokens`, and `reasoning_tokens`, each `int | None`, remaining `None` when omitted by a provider and never coerced to `0`).

There is no scenario suite, custom tool-loop harness, or local result-storage component.

## Proposed source layout

```text
src/empty_mode_eval/
  __init__.py                  # package version export
  __main__.py                  # python -m empty_mode_eval entry point delegating to cli.main
  contracts.py                 # typed request, result (including observed tool_calls), consumed TokenUsage, and Provider protocol
  config.py                    # typed parsing and 3-way parity validation of local environment variables
  providers/
    __init__.py
    direct_responses.py        # 1-round OpenAI Responses API + DefaultAzureCredential adapter
    copilot_empty.py           # 1-round Copilot SDK mode="empty" built-in endpoint adapter
    copilot_default.py         # Copilot SDK default agentic mode built-in endpoint positive tool-use control adapter
  cli.py                       # argument parsing, composition root, and 3-way side-by-side stdout printer
tools/
  architecture_lint.py         # AST-based import-direction and vendor-isolation linter
tests/
  unit/
    test_contracts.py
    test_config.py
    test_direct_responses.py
    test_copilot_empty.py
    test_copilot_default.py
    test_cli.py
  architecture/
    test_architecture.py
  fixtures/architecture/
    valid/
    invalid/
```

`pyproject.toml`, `uv.lock`, `.gitignore`, and `.github/workflows/ci.yml` were created in `M-01`–`M-04` and maintained through `M-07` in `docs/exec-plans/active/plan.md`; `M-08` updates `src/empty_mode_eval/cli.py` and `tests/unit/test_cli.py`.

## Component diagram

```mermaid
flowchart LR
  cli["cli"] --> config["config"]
  cli["cli"] --> contracts["contracts"]
  cli["cli"] --> direct["providers.direct_responses"]
  cli["cli"] --> empty["providers.copilot_empty"]
  cli["cli"] --> default["providers.copilot_default"]
  config["config"] --> contracts["contracts"]
  direct["providers.direct_responses"] --> config["config"]
  direct["providers.direct_responses"] --> contracts["contracts"]
  empty["providers.copilot_empty"] --> config["config"]
  empty["providers.copilot_empty"] --> contracts["contracts"]
  default["providers.copilot_default"] --> config["config"]
  default["providers.copilot_default"] --> contracts["contracts"]
```

Every node in the diagram above uses the exact `Component` name from the unified table below, and every directed edge (`caller --> callee`) matches the `Callers (allowed importers)` column 1-to-1.

## Data flow for the first user-visible path

1. A developer invokes `uv run empty-mode-eval validate-config` or `uv run empty-mode-eval compare [--prompt TEXT] [--system-prompt TEXT] [--repetitions N]`.
2. `cli` parses and validates command-line arguments (`--repetitions >= 1`, non-blank `--prompt` defaulting to a deterministic read-only workspace prompt when omitted, and rejecting unrecognized flags). On invalid or unrecognized arguments, `cli` exits immediately with status code `2` before loading credentials or constructing provider clients.
3. `cli` calls `config.load_config()`, which reads `EMPTY_MODE_EVAL_AZURE_BASE_URL`, `EMPTY_MODE_EVAL_AZURE_DEPLOYMENT`, `EMPTY_MODE_EVAL_COPILOT_MODEL`, `EMPTY_MODE_EVAL_REASONING_EFFORT`, `EMPTY_MODE_EVAL_CONTEXT_TIER`, and optional `EMPTY_MODE_EVAL_TIMEOUT_SECONDS`, verifies `azure_deployment == copilot_model`, and returns an immutable `RuntimeConfig` with `azure_base_url`, `azure_deployment`, and `copilot_model` hidden from `repr()`.
4. `cli` instantiates `DirectResponsesProvider(config)`, `CopilotEmptyProvider(config)`, and `CopilotDefaultProvider(config)`, and builds an `ExecutionRequest(prompt, system_prompt, reasoning_effort=config.reasoning_effort, context_tier=config.context_tier)`.
5. For each repetition `1..N`, `cli` executes `DirectResponsesProvider.execute(request)`, `CopilotEmptyProvider.execute(request)`, and `CopilotDefaultProvider.execute(request)` sequentially:
   - `providers.direct_responses` sends one `client.responses.create(...)` call to the Azure deployment using `DefaultAzureCredential` (`https://ai.azure.com/.default`), passing `model=config.azure_deployment`, `input=request.prompt`, `instructions=request.system_prompt`, and `reasoning={"effort": request.reasoning_effort}` (with no tools and no context-length parameter because the Azure deployment fixes the context window).
   - `providers.copilot_empty` runs one turn on Copilot's built-in endpoint using `CopilotClient(mode="empty")` (`github.use_logged_in_user=True`, `github.capi.enabled=True`, no `inference.providers` BYOK, empty `ToolSet()` with `0` tools, session-level `system_message={"mode": "replace", ...}` inside `mode="empty"` to replace Copilot's ~1,535-token default system prompt with the caller's prompt, `model=config.copilot_model`, `reasoning_effort=request.reasoning_effort`, and `context_tier=request.context_tier`).
   - `providers.copilot_default` runs one user-prompt turn on Copilot's built-in endpoint in Copilot's default agentic mode (`github.use_logged_in_user=True`, `github.capi.enabled=True`, no `inference.providers` BYOK, default built-in tools without passing an empty `ToolSet()`, default system prompt omitting `system_message` when `request.system_prompt is None` or using `system_message={"mode": "append", ...}` otherwise, `model=config.copilot_model`, `reasoning_effort=request.reasoning_effort`, and `context_tier=request.context_tier`), capturing observed built-in tool calls during the turn.
6. Each adapter returns an `ExecutionResult` containing `provider_name`, `model`, `response_text`, `finish_reason`, monotonic `elapsed_ms`, consumed `TokenUsage(input_tokens, output_tokens, cached_tokens, reasoning_tokens)`, and observed `tool_calls`.
7. `cli` renders a 3-way side-by-side human-readable report on stdout showing verified model parity (without echoing raw deployment identifiers per `A-05`), reasoning effort, context tier, and per-provider `elapsed_ms`, observed `tool_calls`, consumed `TokenUsage` fields (`null` when unreported), and full `response_text`.

## Components and contracts

| Contract ID | Component | Owning file / path | Callers (allowed importers) | Public interface, inputs/outputs, and error behavior |
|---|---|---|---|---|
| `C-01` | `contracts` | `src/empty_mode_eval/contracts.py` | `config`, `providers.direct_responses`, `providers.copilot_empty`, `providers.copilot_default`, `cli` | Defines `ReasoningEffort = Literal["none", "minimal", "low", "medium", "high", "xhigh"]`; `ContextTier = Literal["default", "long_context"]`; frozen `ExecutionRequest(prompt: str, system_prompt: str \| None, reasoning_effort: ReasoningEffort, context_tier: ContextTier)` rejecting blank `prompt`; frozen `TokenUsage(input_tokens: int \| None = None, output_tokens: int \| None = None, cached_tokens: int \| None = None, reasoning_tokens: int \| None = None)` holding **only** actual consumed tokens (`None` when omitted by a provider, never coerced to `0`, raising `ValueError` on negative or `bool` values); frozen `ExecutionResult(provider_name: str, model: str, response_text: str, finish_reason: str \| None, usage: TokenUsage, elapsed_ms: float, tool_calls: tuple[str, ...] = ())` validating non-blank `provider_name`/`model`, finite `elapsed_ms >= 0`, and non-blank string entries in `tool_calls`; `ProviderError(Exception)`; and `Provider(Protocol)` with `execute(request: ExecutionRequest) -> ExecutionResult`. |
| `C-02` | `config` | `src/empty_mode_eval/config.py` | `providers.direct_responses`, `providers.copilot_empty`, `providers.copilot_default`, `cli` | Defines `ConfigurationError(ValueError)`, frozen `RuntimeConfig(azure_base_url: str, azure_deployment: str, copilot_model: str, reasoning_effort: ReasoningEffort, context_tier: ContextTier, timeout_seconds: float)` with `azure_base_url`, `azure_deployment`, and `copilot_model` marked `repr=False`, and `load_config(env: Mapping[str, str] \| None = None) -> RuntimeConfig`. Requires `EMPTY_MODE_EVAL_AZURE_BASE_URL` (strict HTTPS URL with hostname and no credentials, query, or fragment), `EMPTY_MODE_EVAL_AZURE_DEPLOYMENT`, `EMPTY_MODE_EVAL_COPILOT_MODEL` (enforcing `azure_deployment == copilot_model` across all three arms), `EMPTY_MODE_EVAL_REASONING_EFFORT` (`ReasoningEffort`), and `EMPTY_MODE_EVAL_CONTEXT_TIER` (`ContextTier`), plus optional positive finite `EMPTY_MODE_EVAL_TIMEOUT_SECONDS` (default `120.0`). Raises `ConfigurationError` naming only variable names and expected constraints, never echoing raw secret or endpoint/deployment values. |
| `C-03` | `providers.direct_responses` | `src/empty_mode_eval/providers/direct_responses.py` | `cli` | Defines `DirectResponsesProvider(config: RuntimeConfig)` implementing `Provider.execute(request: ExecutionRequest) -> ExecutionResult`. Authenticates via `DefaultAzureCredential` and `get_bearer_token_provider(..., "https://ai.azure.com/.default")` and executes one `OpenAI.responses.create` call with `model=config.azure_deployment`, `input=request.prompt`, `instructions=request.system_prompt`, and `reasoning={"effort": request.reasoning_effort}`. Does not send tools or any context-length parameter because Direct Azure Responses uses a deployment-fixed context window. Measures `elapsed_ms` with `time.perf_counter()`, extracts `response_text`, `finish_reason`, consumed `TokenUsage` (`input_tokens`, `output_tokens`, `cached_tokens`, `reasoning_tokens`), and `tool_calls=()`, and raises sanitized `ProviderError` on transport, auth, or schema failure without exposing `azure_base_url`, `azure_deployment`, or tokens. |
| `C-04` | `providers.copilot_empty` | `src/empty_mode_eval/providers/copilot_empty.py` | `cli` | Defines `CopilotEmptyProvider(config: RuntimeConfig)` implementing `Provider.execute(request: ExecutionRequest) -> ExecutionResult`. Executes one round via `CopilotClient(mode="empty")` on Copilot's built-in endpoint (`github.use_logged_in_user=True`, `github.capi.enabled=True`, **no** `inference.providers` BYOK configuration, empty `ToolSet()` with `0` tools, session-level `system_message={"mode": "replace", ...}` inside `mode="empty"` to replace Copilot's ~1,535-token default system prompt with the caller's prompt, `model=config.copilot_model`, `reasoning_effort=request.reasoning_effort`, and `context_tier=request.context_tier`). Measures `elapsed_ms` with `time.perf_counter()`, extracts `response_text`, `finish_reason`, consumed `TokenUsage` (`input_tokens`, `output_tokens`, `cached_tokens`, `reasoning_tokens`), and observed `tool_calls` (expected `()` because `mode="empty"` blocks tools), and raises sanitized `ProviderError` on SDK, auth, or response failure without falling back to another provider or BYOK. |
| `C-05` | `providers.copilot_default` | `src/empty_mode_eval/providers/copilot_default.py` | `cli` | Defines `CopilotDefaultProvider(config: RuntimeConfig)` implementing `Provider.execute(request: ExecutionRequest) -> ExecutionResult`. Executes one user-prompt turn via the Microsoft Copilot SDK in Copilot's default agentic mode on Copilot's built-in endpoint (`github.use_logged_in_user=True`, `github.capi.enabled=True`, **no** `inference.providers` BYOK configuration, omitting `mode="empty"`, preserving Copilot's default built-in tools without passing an empty `ToolSet()`, preserving Copilot's default system prompt by omitting `system_message` when `request.system_prompt is None` or passing `system_message={"mode": "append", "content": request.system_prompt}` when provided, `model=config.copilot_model`, `reasoning_effort=request.reasoning_effort`, and `context_tier=request.context_tier`). Measures total turn `elapsed_ms` with `time.perf_counter()`, captures ordered observed built-in `tool_calls`, extracts `response_text`, `finish_reason`, and consumed `TokenUsage` (`input_tokens`, `output_tokens`, `cached_tokens`, `reasoning_tokens`), and raises sanitized `ProviderError` on SDK, auth, or response failure without falling back to another provider or BYOK. |
| `C-06` | `cli` | `src/empty_mode_eval/cli.py` | none (`__main__.py` entrypoint only) | Defines `build_parser() -> argparse.ArgumentParser` and `main(argv: Sequence[str] \| None = None) -> int` for `empty-mode-eval`. Provides subcommands `validate-config`, `compare [--prompt TEXT] [--system-prompt TEXT] [--repetitions N]`, and `check`. `compare` validates `--repetitions >= 1` and non-blank `--prompt` (using a deterministic read-only default prompt when `--prompt` is omitted), rejects unrecognized flags with exit code `2` before loading config or constructing providers, calls `DirectResponsesProvider`, `CopilotEmptyProvider`, and `CopilotDefaultProvider` directly for each repetition, and prints 3-way side-by-side `response_text`, observed `tool_calls`, `elapsed_ms`, and `TokenUsage` to stdout for human relevance and positive tool-use control review. `check` runs offline repository verification commands only and never makes live network or SDK calls. |

## Dependency rules and invariants

| Rule | Invariant | Planned enforcement check |
|---|---|---|
| `A-01` | **Component dependency direction:** Only the six declared components (`contracts`, `config`, `providers.direct_responses`, `providers.copilot_empty`, `providers.copilot_default`, `cli`) exist under `src/empty_mode_eval/`. Internal imports must match the unified table's `Callers (allowed importers)` column (`contracts` imports no internal module; `config` imports only `contracts`; each provider imports only `contracts` and `config`; `cli` imports `contracts`, `config`, and the three providers; only `__main__.py` imports `cli`). | `tools/architecture_lint.py` and `tests/architecture/test_architecture.py` (with valid and invalid fixture trees under `tests/fixtures/architecture/`). |
| `A-02` | **Provider and vendor SDK isolation:** `providers.direct_responses`, `providers.copilot_empty`, and `providers.copilot_default` never import one another. `openai` and `azure.identity` imports are confined to `src/empty_mode_eval/providers/direct_responses.py`; Copilot SDK imports are confined to `src/empty_mode_eval/providers/copilot_empty.py` and `src/empty_mode_eval/providers/copilot_default.py`. | `tools/architecture_lint.py` and `tests/architecture/test_architecture.py` (with valid and invalid vendor-leak/cross-adapter fixtures). |
| `A-03` | **3-way parity and built-in endpoint invariants:** `load_config()` requires `EMPTY_MODE_EVAL_AZURE_BASE_URL`, `EMPTY_MODE_EVAL_AZURE_DEPLOYMENT`, `EMPTY_MODE_EVAL_COPILOT_MODEL`, `EMPTY_MODE_EVAL_REASONING_EFFORT`, and `EMPTY_MODE_EVAL_CONTEXT_TIER`, and rejects `azure_deployment != copilot_model`. `providers.copilot_empty` targets Copilot's built-in endpoint via `CopilotClient(mode="empty")` (`github.use_logged_in_user=True`, `github.capi.enabled=True`, empty `ToolSet()`, session-level `system_message={"mode": "replace", ...}` inside `mode="empty"` to replace Copilot's ~1,535-token default system prompt, `context_tier=request.context_tier`) and never configures `inference.providers` (no BYOK). `providers.copilot_default` targets Copilot's built-in endpoint (`github.use_logged_in_user=True`, `github.capi.enabled=True`, default agentic mode without `mode="empty"`, default built-in tools without an empty `ToolSet()`, default system prompt without `"replace"`, `context_tier=request.context_tier`) and never configures `inference.providers` (no BYOK). `providers.direct_responses` relies on the Azure deployment's fixed context window and never passes context-length overrides or conflates context length with `max_output_tokens`. | Unit tests in `tests/unit/test_config.py`, `tests/unit/test_direct_responses.py`, `tests/unit/test_copilot_empty.py`, and `tests/unit/test_copilot_default.py`. |
| `A-04` | **Strict consumed-only `TokenUsage`, tool-call observability, and boundary parsing:** `TokenUsage` contains only actual consumed tokens (`input_tokens`, `output_tokens`, `cached_tokens`, `reasoning_tokens`), never configuration or limit fields. Missing telemetry fields remain `None` (never coerced to `0`), and negative, boolean, or malformed token counts raise typed errors (`ValueError` / `ProviderError`). `ExecutionResult.tool_calls` holds only immutable non-blank observed tool names (`tuple[str, ...]`) and rejects blank or non-string entries with `ValueError`. | Unit tests in `tests/unit/test_contracts.py`, `tests/unit/test_direct_responses.py`, `tests/unit/test_copilot_empty.py`, and `tests/unit/test_copilot_default.py`. |
| `A-05` | **Redaction and offline verification isolation:** `EMPTY_MODE_EVAL_AZURE_BASE_URL`, `EMPTY_MODE_EVAL_AZURE_DEPLOYMENT`, and credential material stay local and never appear in `repr(RuntimeConfig)`, `ConfigurationError`, `ProviderError`, stdout, stderr, logs, or committed files across all three providers and `cli`. Unit tests, architecture tests, `uv run empty-mode-eval check`, and `.github/workflows/ci.yml` remain strictly offline/mocked and never make live network or SDK calls. | Unit tests in `tests/unit/test_config.py`, `tests/unit/test_direct_responses.py`, `tests/unit/test_copilot_empty.py`, `tests/unit/test_copilot_default.py`, and `tests/unit/test_cli.py`, plus `uv run empty-mode-eval check` and `.github/workflows/ci.yml`. |

The v1 5-component checks (`tools/architecture_lint.py`, `tests/architecture/test_architecture.py`, and `.github/workflows/ci.yml`) were built first in `M-01` and run through `M-04`; the 6-component 3-way checks (`A-01`..`A-05` and `C-01`..`C-06`) were expanded first in `M-05` and verified through `M-07`. The `M-08` `C-06`/`A-05` CLI update is designed, not yet enforced, and must run the full offline verification gate (`uv run empty-mode-eval check`, architecture linter, structural tests, and unit tests) on `M-08` and every pull request. `design.md` describes intent only and is not enforcement.

## Configuration and local environment handling

Read target and 3-way parity settings exclusively from environment variables parsed by `config.load_config()`:

- `EMPTY_MODE_EVAL_AZURE_BASE_URL` (required): HTTPS base URL for the direct Azure deployment.
- `EMPTY_MODE_EVAL_AZURE_DEPLOYMENT` (required): Azure deployment model name.
- `EMPTY_MODE_EVAL_COPILOT_MODEL` (required): Copilot SDK model name shared by `providers.copilot_empty` and `providers.copilot_default`; must equal `EMPTY_MODE_EVAL_AZURE_DEPLOYMENT`.
- `EMPTY_MODE_EVAL_REASONING_EFFORT` (required): `none | minimal | low | medium | high | xhigh` shared across all three arms.
- `EMPTY_MODE_EVAL_CONTEXT_TIER` (required): `default | long_context` shared by both Copilot SDK arms (`providers.copilot_empty` and `providers.copilot_default`).
- `EMPTY_MODE_EVAL_TIMEOUT_SECONDS` (optional, default `120`): positive finite timeout in seconds.

Use `DefaultAzureCredential` with scope `https://ai.azure.com/.default` for the direct Azure arm and Copilot's logged-in user authentication for both built-in Copilot SDK arms; never accept static bearer tokens in configuration. Developers may set `UV_DEFAULT_INDEX` in their local environment to resolve packages, without committing the index URL or credentials to `pyproject.toml`, `uv.lock`, or CI workflows.
