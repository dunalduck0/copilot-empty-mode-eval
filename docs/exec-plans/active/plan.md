# Implementation plan: Copilot SDK 3-way empty-mode evaluation

Owner: Mei (@dunalduck0)   Created: 2026-12-07   Updated: 2026-12-09   Status: draft awaiting user approval

## Goal

Build a six-component Python 3.12+ CLI and importable package (`contracts`, `config`, `providers.direct_responses`, `providers.copilot_empty`, `providers.copilot_default`, `cli`) that runs a 3-way comparison of:

1. **One round of a direct Azure LLM deployment API call** (`OpenAI` Responses API + `DefaultAzureCredential` with scope `https://ai.azure.com/.default`, no tools).
2. **One round of Microsoft Copilot SDK configured with `mode="empty"` on Copilot's built-in endpoint** (no BYOK LLM endpoint, empty `ToolSet()`, replaced system prompt).
3. **One turn of Microsoft Copilot SDK default agentic mode on Copilot's built-in endpoint** (no BYOK LLM endpoint, default built-in tools, default system prompt) as a positive tool-use control showing default mode invokes built-in tools while `mode="empty"` blocks them.

Enforce matched model parity (`EMPTY_MODE_EVAL_AZURE_DEPLOYMENT == EMPTY_MODE_EVAL_COPILOT_MODEL`), shared reasoning effort (`EMPTY_MODE_EVAL_REASONING_EFFORT`), and shared Copilot SDK context tier (`EMPTY_MODE_EVAL_CONTEXT_TIER`, noting Direct Azure Responses has a deployment-fixed context window), and print 3-way side-by-side `response_text`, observed `tool_calls`, `elapsed_ms`, and actual consumed `TokenUsage` (`input_tokens`, `output_tokens`, `cached_tokens`, `reasoning_tokens`) to stdout for human relevance and tool-use judgment.

## Execution policy

- Use Python 3.12+ and `uv`; allow developers to set `UV_DEFAULT_INDEX` locally. Never commit the index URL, credentials, Azure endpoint, or deployment value.
- Use the current worktree-assigned branch and execute milestones serially (`M-01` through `M-04`) in ID order. Do not create or switch branches.
- Implement the architecture linter (`tools/architecture_lint.py`), structural fixture tests (`tests/architecture/`), and CI workflow (`.github/workflows/ci.yml`) **first in `M-01`** so they run repeatedly on every subsequent milestone (`M-02` through `M-04`) and on every pull request — never as a one-off check at the end.
- This plan is a draft. Do not start implementation until the user explicitly approves it. Pushes, pull requests, and merges require separate explicit authorization; any merge requires human review and approval of its exact revision.
- Live network or SDK calls are never run by unit tests, architecture tests, or CI, and require explicit user opt-in via `--live` after all offline checks pass.

## Milestones

### M-01: Scaffold `uv` project, AST architecture linter, structural fixture tests, and CI gate (`A-01`, `A-02`)

- **Depends on:** none; explicit user approval of this plan required before starting.
- **Owns:** `pyproject.toml`, `uv.lock`, `.gitignore`, `src/empty_mode_eval/__init__.py`, `tools/architecture_lint.py`, `tests/architecture/test_architecture.py`, `tests/fixtures/architecture/valid/`, `tests/fixtures/architecture/invalid/`, `.github/workflows/ci.yml`.
- **Work:** Initialize the Python 3.12+ `uv` project (`ruff`, `pyright`, `pytest`) without committing any private `UV_DEFAULT_INDEX` URL or credentials. Implement the AST-based static architecture linter in `tools/architecture_lint.py` enforcing `A-01` (exact 6-component dependency graph matching the unified table in `docs/design-docs/design.md` and forbidding undeclared components/modules under `src/empty_mode_eval/`) and `A-02` (3-provider mutual isolation across `providers.direct_responses`, `providers.copilot_empty`, and `providers.copilot_default`, confinement of `openai`/`azure.identity` imports to `providers/direct_responses.py`, and confinement of Copilot SDK imports to `providers/copilot_empty.py` and `providers/copilot_default.py`). Create a valid fixture tree under `tests/fixtures/architecture/valid/` that passes and separate invalid fixture trees under `tests/fixtures/architecture/invalid/` (reverse-layer import, adapter-to-adapter import including `copilot_empty` <-> `copilot_default` and `direct_responses` <-> `copilot_default`, vendor SDK import outside its owning adapter(s), and undeclared component package) that fail with diagnostics naming the rule ID (`A-01` or `A-02`), file/line location, and remediation. Configure `.github/workflows/ci.yml` to run `tools/architecture_lint.py`, `pytest tests/architecture -q`, `ruff`, `pyright`, and `pytest tests/unit -q` on every push and pull request so every subsequent milestone and PR is checked automatically.
- **Done when:** `uv sync --locked`, `uv run ruff format --check .`, `uv run ruff check .`, `uv run pyright`, `uv run python tools/architecture_lint.py`, `uv run pytest tests/architecture -q`, and `uv build` pass, proving both valid and invalid architecture fixtures work before any application component is added, and `uv.lock` contains no private index URL or credentials.

### M-02: Implement `contracts` (`C-01`) and `config` (`C-02`, `A-03`, `A-04`, `A-05`)

- **Depends on:** M-01.
- **Owns:** `src/empty_mode_eval/contracts.py`, `src/empty_mode_eval/config.py`, `tests/unit/test_contracts.py`, `tests/unit/test_config.py`.
- **Work:** Implement `C-01` in `src/empty_mode_eval/contracts.py` (`ReasoningEffort`, `ContextTier`, frozen `ExecutionRequest`, frozen consumed-only `TokenUsage` with `input_tokens`, `output_tokens`, `cached_tokens`, and `reasoning_tokens`, frozen `ExecutionResult` including validated `tool_calls: tuple[str, ...] = ()`, `ProviderError`, and `Provider` protocol). Implement `C-02` in `src/empty_mode_eval/config.py` (`ConfigurationError`, frozen `RuntimeConfig` with `repr=False` on `azure_base_url` and `azure_deployment`, and `load_config()` enforcing required `EMPTY_MODE_EVAL_AZURE_BASE_URL`, `EMPTY_MODE_EVAL_AZURE_DEPLOYMENT`, `EMPTY_MODE_EVAL_COPILOT_MODEL`, `azure_deployment == copilot_model`, `EMPTY_MODE_EVAL_REASONING_EFFORT`, `EMPTY_MODE_EVAL_CONTEXT_TIER`, and positive finite `EMPTY_MODE_EVAL_TIMEOUT_SECONDS`). Add positive and negative unit tests covering `C-01`, `C-02`, `A-03` (3-way parity validation), `A-04` (consumed-only `TokenUsage` validation, `None` preservation, and `tool_calls` validation), and `A-05` (redaction in errors and `repr`).
- **Done when:** `uv run python tools/architecture_lint.py`, `uv run pytest tests/architecture -q`, `uv run pytest tests/unit/test_contracts.py tests/unit/test_config.py -q`, `uv run ruff format --check .`, `uv run ruff check .`, and `uv run pyright` all pass.

### M-03: Implement `providers.direct_responses` (`C-03`), `providers.copilot_empty` (`C-04`), and `providers.copilot_default` (`C-05`) adapters

- **Depends on:** M-02.
- **Owns:** `pyproject.toml`, `uv.lock`, `src/empty_mode_eval/providers/__init__.py`, `src/empty_mode_eval/providers/direct_responses.py`, `src/empty_mode_eval/providers/copilot_empty.py`, `src/empty_mode_eval/providers/copilot_default.py`, `tests/unit/test_direct_responses.py`, `tests/unit/test_copilot_empty.py`, `tests/unit/test_copilot_default.py`.
- **Work:** Implement `C-03` (`DirectResponsesProvider` using `OpenAI` Responses API `client.responses.create` + `DefaultAzureCredential` with scope `https://ai.azure.com/.default`, passing `model=config.azure_deployment`, `input=request.prompt`, `instructions=request.system_prompt`, and `reasoning={"effort": request.reasoning_effort}` without tools or any context-length parameter because Direct Azure Responses uses a deployment-fixed context window, returning `tool_calls=()`). Implement `C-04` (`CopilotEmptyProvider` using Microsoft Copilot SDK `mode="empty"` on Copilot's built-in endpoint with `github.use_logged_in_user=True`, `github.capi.enabled=True`, **no** `inference.providers` BYOK configuration, empty `ToolSet()` with `0` tools, `system_message={"mode": "replace", ...}`, `model=config.copilot_model`, `reasoning_effort=request.reasoning_effort`, and `context_tier=request.context_tier`, capturing observed `tool_calls`, expected `()`). Implement `C-05` (`CopilotDefaultProvider` using Microsoft Copilot SDK default agentic mode on Copilot's built-in endpoint with `github.use_logged_in_user=True`, `github.capi.enabled=True`, **no** `inference.providers` BYOK configuration, omitting `mode="empty"`, preserving Copilot's default built-in tools without passing an empty `ToolSet()`, preserving Copilot's default system prompt by omitting `system_message` when `request.system_prompt is None` or using `system_message={"mode": "append", ...}` otherwise, `model=config.copilot_model`, `reasoning_effort=request.reasoning_effort`, and `context_tier=request.context_tier`, capturing ordered observed built-in `tool_calls`). For all three adapters, measure `elapsed_ms` via `time.perf_counter()`, parse consumed `TokenUsage` (`input_tokens`, `output_tokens`, `cached_tokens`, `reasoning_tokens`) keeping absent fields as `None`, and sanitize `ProviderError` messages so endpoint, deployment, and token values never leak.
- **Done when:** `uv run python tools/architecture_lint.py`, `uv run pytest tests/architecture -q`, `uv run pytest tests/unit -q`, `uv run ruff format --check .`, `uv run ruff check .`, and `uv run pyright` pass with zero live network or SDK calls, verifying `A-01`..`A-05`, `C-03`, `C-04`, and `C-05`.

### M-04: Implement `cli` composition root, 3-way side-by-side stdout comparison (`C-06`), and `empty-mode-eval check`

- **Depends on:** M-03.
- **Owns:** `pyproject.toml`, `src/empty_mode_eval/cli.py`, `src/empty_mode_eval/__main__.py`, `tests/unit/test_cli.py`, `.github/workflows/ci.yml`.
- **Work:** Implement `C-06` (`build_parser()` and `main()`) supporting `validate-config`, `compare [--prompt TEXT] [--system-prompt TEXT] [--repetitions N] [--live]`, and `check`. Require `--live` before constructing or calling live providers in `compare`, validate `--repetitions >= 1` and non-blank prompt (defaulting to a deterministic read-only prompt suitable for exercising the positive tool-use control), invoke `DirectResponsesProvider`, `CopilotEmptyProvider`, and `CopilotDefaultProvider` sequentially for each repetition, and print 3-way side-by-side `response_text`, observed `tool_calls`, `elapsed_ms`, and consumed `TokenUsage` (`input_tokens`, `output_tokens`, `cached_tokens`, `reasoning_tokens`) to stdout for human relevance and positive tool-use control review. Wire `uv run empty-mode-eval check` to run `ruff format --check .`, `ruff check .`, `pyright`, `python tools/architecture_lint.py`, `pytest tests/unit -q`, `pytest tests/architecture -q`, and `uv build`, and include `uv run empty-mode-eval check` in `.github/workflows/ci.yml`.
- **Done when:** `uv run python tools/architecture_lint.py`, `uv run pytest tests/architecture -q`, `uv run pytest tests/unit -q`, `uv run empty-mode-eval check`, and `uv build` all pass offline, leaving opt-in live 3-way execution gated behind `uv run empty-mode-eval compare --live --repetitions 1` when explicitly requested by the user.

## Verification gate

All commands below are planned for implementation starting in `M-01` (with `empty-mode-eval check` added in `M-04`) and are run repeatedly across every milestone and pull request:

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

## Progress log

- 2026-12-09 PLAN UPDATED IN PLACE — reset milestones to `M-01` through `M-04` for the 5-component 1-round comparison (Direct Azure Responses API vs. Copilot SDK `mode="empty"` built-in endpoint, model/reasoning/context-tier parity, consumed-only `TokenUsage`, and side-by-side stdout output for human relevance review), ordering the AST architecture linter, structural fixture tests, and CI gate first in `M-01` so they run repeatedly on every subsequent milestone (`M-02`..`M-04`) and pull request. Status: draft awaiting user approval.
- 2026-12-09 PLANNER APPROVED — revision bddf445c7ef02821c9f17a96064d0016ca7c07fa
- 2026-12-09 PLAN UPDATED IN PLACE — expanded to a 6-component 3-way comparison by adding `providers.copilot_default` (`C-05`, shifting `cli` to `C-06`) for Copilot SDK default agentic mode (default built-in tools and default system prompt on Copilot's built-in endpoint, no BYOK) sharing the same matched model, reasoning effort, and context tier as a positive tool-use control, and added `ExecutionResult.tool_calls` observability across `contracts`, adapters, `cli`, and `A-01`..`A-05` verification. Status: draft awaiting user approval.
