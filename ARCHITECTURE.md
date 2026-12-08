# Architecture

Owner: Mei (@dunalduck0)   Status: proposed

The CLI and Python package compare a direct Azure Foundry Responses API adapter with a Copilot SDK adapter configured for `mode="empty"`. Both adapters implement one typed provider contract; the evaluation engine depends on that contract, not on either vendor SDK. The CLI composes providers, runs deterministic scenarios, and writes sanitized local evidence.

The component tree, permitted dependency edges, data flow, and public contracts are specified in [`docs/design-docs/design.md`](docs/design-docs/design.md). Executable architecture checks are planned in [`docs/exec-plans/active/plan.md`](docs/exec-plans/active/plan.md), with their positive and negative cases in [`docs/verification.md`](docs/verification.md).

**Enforcement status: not implemented.** The diagram and this document do not enforce dependency rules; only the planned linter, structural tests, and repository gate can do that.
