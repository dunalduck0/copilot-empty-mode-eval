# Verification specification

This document specifies verification commands, positive and negative cases, and observable outcomes. Execution status and evidence belong in the `Progress` log of `docs/exec-plans/active/plan.md`.

## Architecture and contract checks

| Rule / contract | Positive case | Negative case | Command | Expected result |
|---|---|---|---|---|
| A-01 dependency direction | `contracts <- providers`; evaluation depends on the provider protocol | Import evaluation from contracts or import a concrete SDK adapter from evaluation | `uv run pytest tests/architecture -q` | Valid fixture passes; invalid fixture fails with A-01 and the offending path |
| A-02 provider isolation | Direct adapter imports only OpenAI/Azure Identity; SDK adapter imports only Copilot SDK | Direct and SDK adapters import one another, or a vendor SDK appears outside its adapter | `uv run pytest tests/architecture -q` | Valid fixture passes; invalid fixture fails with an A-02 diagnostic |
| A-03 typed boundaries and usage | Valid Responses/SDK objects parse; absent cached usage remains `null` | Malformed required response/config field is rejected; missing usage is incorrectly coerced to zero | `uv run pytest tests/unit -q` | Valid boundary cases pass; malformed required input raises a typed error; optional usage remains null |
| A-04 private configuration | Synthetic config produces a sanitized artifact | Fake endpoint, deployment, or token marker is written to JSONL/log output | `uv run pytest tests/unit -q` | Safe artifact passes; secret-marker assertion fails if any sensitive value is persisted |
| A-05 tool contract | S-004 and S-005 return deterministic tool events/results for both adapters | Unknown tool or malformed arguments are silently accepted or omitted from counts | `uv run pytest tests/unit -q` | Valid one/multi-step loops pass; invalid input raises a typed error and is counted/reported |
| C-01 `Provider.execute` | A valid typed request returns a typed result from each adapter | Invalid request is accepted or SDK failure silently falls back to direct API | `uv run pytest tests/unit -q` | Each adapter satisfies the shared contract; invalid input fails explicitly |
| C-02 `load_config` | Valid private local config parses to `RuntimeConfig` | Missing/invalid required value is accepted or echoed in an error | `uv run pytest tests/unit -q` | Valid config passes; invalid config raises a typed, redacted error |
| C-03 `TokenUsage` | Input/output counts parse and absent cached count remains `null` | Missing values become zero or malformed counts are accepted | `uv run pytest tests/unit -q` | Valid fields parse; optional fields stay null and malformed data is rejected |
| C-04 deterministic tool contract | Valid declared tool returns the fixture result and increments counts | Unknown tool or malformed JSON arguments are executed or hidden | `uv run pytest tests/unit -q` | Valid tool loop passes; invalid call fails explicitly and is represented in results |
| C-05 `EvaluationRecord` / JSONL | Typed paired records serialize to ignored local storage | Sensitive markers or malformed records are persisted | `uv run pytest tests/unit -q` | Records validate and serialize safely; negative marker/shape checks fail |

The structural suite must prove invalid fixtures are rejected; merely running a linter against valid production files is insufficient. Every diagnostic should identify its rule, source location, and remediation.

## Evaluation checks

| Scenario | Offline verification | Explicit live verification | Required evidence |
|---|---|---|---|
| S-001 single text call | Mocked matched-pair test in `uv run pytest tests/unit -q` | After the offline gate and explicit user request: `uv run empty-mode-eval compare --scenario S-001 --live --repetitions 1` | Both outcomes, request counts, elapsed time, token fields or null, and exact/normalized discrepancy |
| S-002 multi-message input | Contract tests assert role/order mapping for each adapter | After the offline gate and explicit user request: `uv run empty-mode-eval compare --scenario S-002 --live --repetitions 1` | Supported/unsupported input shape and response status |
| S-003 structured output | Fake response parsing and capability matrix tests | After the offline gate and explicit user request: `uv run empty-mode-eval compare --scenario S-003 --live --repetitions 1` | Structured-output support, returned shape, and error details |
| S-004 single tool call | Fake tool result; assert schema, tool count, and final answer | After the offline gate and explicit user request: `uv run empty-mode-eval compare --scenario S-004 --live --repetitions 1` | Tool request/result sequence and execution count |
| S-005 multi-step tool loop | Fake multi-turn loop; assert deterministic sequence and termination | After the offline gate and explicit user request: `uv run empty-mode-eval compare --scenario S-005 --live --repetitions 1` | Each tool event, model call count, loop wall time, and final discrepancy |

For each paired run, compare identical fixture inputs. Record exact and normalized equality, sequence-similarity value, and first differing position; do not score answer quality or invent a pass threshold. Record input, output, and cached-token counts separately as nullable values. Measure elapsed time with a monotonic clock. Do not infer dollar charges from tokens or time.

## Offline gate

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

Expected: all offline checks pass without Azure credentials or network calls to the model. CI must run the same gate and include the negative architecture fixtures.

## Live-call safety

Live comparisons are opt-in only after the offline gate passes and the user explicitly requests a call. Supply endpoint and deployment through private local configuration; authenticate with the local Azure identity using `DefaultAzureCredential` and scope `https://ai.azure.com/.default`. Do not include target values or credentials in command arguments, logs, JSONL, or committed files. Developers may set `UV_DEFAULT_INDEX` locally without tracking its URL or credentials.

Bounded smoke command:

```text
uv run empty-mode-eval compare --scenario S-001 --live --repetitions 1
```

Expected: exactly one paired scenario run; sanitized local evidence under ignored `run-data/evidence/`; no automatic retries or additional scenarios. If the SDK cannot target the configured deployment or does not expose a usage field, report the limitation instead of substituting a provider or a fabricated value.
