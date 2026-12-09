# Architecture

Owner: Mei (@dunalduck0)   Status: proposed

The CLI and Python package evaluate whether Microsoft Copilot SDK configured with `mode="empty"` using Copilot's **built-in endpoint** (no BYOK LLM endpoint) can replace **one round of a direct Azure LLM deployment API call** (`OpenAI` Responses API authenticated with `DefaultAzureCredential` and scope `https://ai.azure.com/.default`).

The repository is structured around five components (`contracts`, `config`, `providers.direct_responses`, `providers.copilot_empty`, and `cli`). `config` validates local environment settings and enforces model parity (`EMPTY_MODE_EVAL_AZURE_DEPLOYMENT == EMPTY_MODE_EVAL_COPILOT_MODEL`), reasoning effort (`EMPTY_MODE_EVAL_REASONING_EFFORT`), and Copilot SDK context tier (`EMPTY_MODE_EVAL_CONTEXT_TIER`, while Direct Azure Responses uses the deployment's fixed context window). Both provider adapters implement the shared `Provider` contract in `contracts` and return a single-round `ExecutionResult` with `response_text`, monotonic `elapsed_ms`, and actual consumed `TokenUsage` (`input_tokens`, `output_tokens`, `cached_tokens`, `reasoning_tokens`). `cli` is the composition root that invokes both adapters directly and prints their side-by-side results to stdout for human relevance review, with no automated string-matching metrics and no result-storage layer.

The component tree, permitted dependency edges, data flow, and unified component contracts (`C-01`..`C-05`) are specified in [`docs/design-docs/design.md`](docs/design-docs/design.md). Executable architecture checks are planned in [`docs/exec-plans/active/plan.md`](docs/exec-plans/active/plan.md), with their positive and negative cases in [`docs/verification.md`](docs/verification.md).

**Enforcement status: not implemented.** The diagram and this document do not enforce dependency rules; only the planned linter, structural tests, and CI/repository gate (built first in `M-01` and run repeatedly on every subsequent milestone commit and pull request) can do that.
