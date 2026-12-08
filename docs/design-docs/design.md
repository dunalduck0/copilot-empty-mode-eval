# Empty-mode Azure evaluation design

Owner: Mei (@dunalduck0)   Status: proposed, not implemented

## Purpose and scope

Determine, without assuming equivalence, whether the Microsoft Copilot SDK configured with `mode="empty"` can use the same Azure Foundry Responses deployment as a direct Python `OpenAI` client authenticated with `DefaultAzureCredential` and scope `https://ai.azure.com/.default`.

The CLI and importable Python package compare:

- Single-call response behavior and request/response API compatibility.
- Deterministic one-call and multi-step tool loops.
- Input, output, and cached-token usage when each provider exposes it.
- Per-call latency and total scenario wall time.
- Answer discrepancy using exact and normalized equality, sequence similarity, and first-difference location.

Do not treat matching text as proof of API compatibility or tool-loop equivalence. Do not invent a pass threshold for answer similarity. A dollar cost is reported only if an adapter exposes an authoritative value and unit; elapsed time and token counts are not converted into estimated charges.

## Proposed source layout

```text
src/empty_mode_eval/
  contracts.py                 # typed provider, scenario, result, and usage contracts
  config.py                    # typed parsing of local runtime configuration
  providers/
    direct_responses.py        # OpenAI Responses API + Azure Identity
    copilot_empty.py           # Copilot SDK adapter; mode="empty"
  evaluation/
    scenarios.py               # deterministic S-001 through S-005
    runner.py                  # paired calls, repetitions, timing, tool-loop counts
    comparison.py              # compatibility fields and answer discrepancy
  artifacts/
    jsonl.py                   # local sanitized append-only records
    report.py                  # queryable summary from JSONL records
  cli.py                       # command parsing and composition root
  __main__.py
tests/
  unit/
  architecture/
  fixtures/architecture/
    valid/
    invalid/
run-data/evidence/             # local and git-ignored
```

`pyproject.toml`, `uv.lock`, `.gitignore`, and CI configuration are created by implementation milestones, not by this design.

## Component diagram

```mermaid
flowchart LR
  CLI[CLI / composition root] --> Config[Typed configuration]
  CLI --> Engine[Evaluation engine]
  CLI --> Store[JSONL and report storage]
  Engine --> Contracts[Typed contracts]
  Store --> Contracts
  Direct[Direct Responses adapter] --> Config
  Direct --> Contracts
  Empty[Copilot SDK empty adapter] --> Config
  Empty --> Contracts
  Direct --> Target[Same locally configured Azure deployment]
  Empty --> Target
  CLI --> Direct
  CLI --> Empty
  Scenarios[Deterministic scenario set] --> Contracts
  Engine --> Scenarios
```

The engine uses the provider protocol in `contracts.py`; it does not import either adapter or vendor SDK. The CLI is the composition root. The adapter and storage packages do not depend on one another.

## Components and contracts

| Component | Responsibility | Public contract |
|---|---|---|
| `contracts` | Typed, vendor-neutral boundaries | `Provider.execute(ExecutionRequest) -> ExecutionResult`; `Scenario`; `ToolSpec`; `ToolCall`; `TokenUsage`; `EvaluationRecord` |
| `config` | Parse environment/local config once | `load_config() -> RuntimeConfig`; invalid/missing required values raise typed configuration errors without echoing values |
| `providers.direct_responses` | Direct baseline | Uses Python `OpenAI` Responses API and Azure Identity token provider with `DefaultAzureCredential` and the specified scope; returns the provider contract |
| `providers.copilot_empty` | SDK test arm | Uses the documented Copilot SDK API with `mode="empty"`; must target the same locally configured endpoint/deployment if the SDK supports it; unsupported setup is reported, not silently replaced |
| `evaluation` | Matched execution and comparison | `run_pair(scenario, providers, repetitions) -> list[EvaluationRecord]`; runs identical fixture inputs and reports differences without grading answer quality |
| `artifacts` | Persist and summarize results | Writes sanitized JSONL and a local summary under ignored `run-data/`; never stores credentials, endpoint, or deployment values |
| `cli` | User-facing entry and composition | `validate-config`, `compare`, and `report`; live network access requires an explicit `--live` flag |

### Typed data

- `ExecutionRequest`: scenario ID, typed messages, output requirements, and optional deterministic tool definitions/results.
- `ExecutionResult`: answer text, normalized finish/status data, tool events, `TokenUsage`, `elapsed_ms`, `model_call_count`, and `tool_execution_count`.
- `TokenUsage`: `input_tokens`, `output_tokens`, and `cached_tokens`, each `int | None`. Missing provider telemetry remains null; it is never converted to zero.
- `EvaluationRecord`: run/scenario IDs, adapter label, repetition, response and compatibility fields, elapsed times, usage, tool counts, and discrepancy diagnostics.
- Parse external configuration, Responses API objects, and SDK events at their adapter boundaries into these models. Malformed required fields raise typed errors; optional or undocumented usage values remain absent.

### Boundary contract IDs

| Contract | Caller and provider | Required behavior |
|---|---|---|
| C-01 `Provider.execute(request) -> result` | Evaluation engine calls either adapter | Accept the same typed `ExecutionRequest`; return `ExecutionResult` or a typed provider error. Never silently substitute the other adapter. |
| C-02 `load_config() -> RuntimeConfig` | CLI calls config | Parse the private target and runtime options; reject missing/invalid required values without echoing them. |
| C-03 `TokenUsage` | Adapters parse provider usage; evaluator/report consumes it | Keep input, output, and cached counts separate and nullable; absent is `None`, not zero. |
| C-04 deterministic tool contract | Scenario runner calls the selected adapter/tool harness | Validate tool name and JSON arguments; return fixture results only; report every model call and tool execution. |
| C-05 `EvaluationRecord` / JSONL writer | Evaluator returns records; CLI passes them to storage | Write one sanitized, typed record per provider execution and a paired discrepancy summary under ignored local storage. |

### Scenarios

Use the fixed, non-sensitive fixtures S-001 through S-005:

| ID | Purpose |
|---|---|
| S-001 | One simple text request and response. |
| S-002 | Multi-message input to check role and ordering behavior. |
| S-003 | Structured-output request to compare supported request/response fields. |
| S-004 | One deterministic tool call with a local fixture result. |
| S-005 | A multi-step tool loop with deterministic local results. |

All tools are fakes backed by fixture data; no scenario has external side effects. Send equivalent supported input to each adapter. If one adapter cannot express a request, record the unsupported capability and error rather than changing the scenario.

## Dependency rules and invariants

| Rule | Invariant |
|---|---|
| A-01 | `contracts` imports no application package. `config`, providers, evaluation, and artifacts may import contracts. Providers may import config. Evaluation may depend only on contracts and scenario definitions, never on a concrete provider or SDK. CLI composes the components; no package imports CLI. |
| A-02 | The direct and Copilot adapters never import each other. Vendor SDK imports are confined to their respective adapter files. |
| A-03 | Environment values, API responses, and SDK events are parsed into typed models at their boundaries. Absent usage fields remain `None`; malformed required fields fail explicitly. |
| A-04 | Endpoint, deployment, access tokens, and credential material are never written to logs, JSONL, reports, fixtures, or committed configuration. |
| A-05 | Both adapters receive the same deterministic scenario and tool contract. Tool names/arguments/results are validated; unknown tools or malformed arguments fail explicitly and are counted. |

The architecture linter and structural tests enforce A-01 and A-02. Focused parsing, redaction, and tool-contract tests enforce A-03 through A-05. All checks must run in the repository gate. Reviews do not substitute for these checks. `design.md` itself is not enforcement.

## Configuration and artifact handling

Read endpoint and deployment values only from developer-local environment/configuration, using app-specific variable names chosen by T-01. Use `DefaultAzureCredential`; do not accept static bearer tokens as configuration. The Azure scope above is a requirement, not a credential.

Developers may configure the Python package index through developer-local `UV_DEFAULT_INDEX`. Do not put its URL or authentication material in tracked files; keep the lockfile and public CI usable without this override. Persist a non-sensitive model label, not endpoint/deployment values. Store test responses and evidence only in the git-ignored `run-data/` directory.
