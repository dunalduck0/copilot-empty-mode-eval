"""Typed execution contracts, consumed tokens, tool-call observability, and Provider (`C-01`)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Final, Literal, Protocol, cast, runtime_checkable

ReasoningEffort = Literal["none", "minimal", "low", "medium", "high", "xhigh"]
ContextTier = Literal["default", "long_context"]

REASONING_EFFORT_VALUES: Final[tuple[ReasoningEffort, ...]] = (
    "none",
    "minimal",
    "low",
    "medium",
    "high",
    "xhigh",
)
CONTEXT_TIER_VALUES: Final[tuple[ContextTier, ...]] = (
    "default",
    "long_context",
)


def _validate_consumed_token_count(field_name: str, value: object) -> None:
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{field_name} must be a non-negative int or None.")


def _validate_tool_calls(value: object) -> None:
    if not isinstance(value, tuple):
        raise ValueError("tool_calls must be a tuple of non-blank strings.")
    for item in cast(tuple[object, ...], value):
        if not isinstance(item, str) or not item.strip():
            raise ValueError("tool_calls must contain only non-blank strings.")


@dataclass(frozen=True)
class ExecutionRequest:
    """Immutable prompt and 3-way parity parameters passed to each provider (`C-01`)."""

    prompt: str
    system_prompt: str | None
    reasoning_effort: ReasoningEffort
    context_tier: ContextTier

    def __post_init__(self) -> None:
        if not self.prompt.strip():
            raise ValueError("prompt must be a non-blank string.")
        if self.reasoning_effort not in REASONING_EFFORT_VALUES:
            allowed_efforts = ", ".join(REASONING_EFFORT_VALUES)
            raise ValueError(f"reasoning_effort must be one of: {allowed_efforts}.")
        if self.context_tier not in CONTEXT_TIER_VALUES:
            allowed_tiers = ", ".join(CONTEXT_TIER_VALUES)
            raise ValueError(f"context_tier must be one of: {allowed_tiers}.")


@dataclass(frozen=True)
class TokenUsage:
    """Actual consumed token counts reported by a provider (`C-01`, `A-04`).

    Contains only consumed token fields (`input_tokens`, `output_tokens`,
    `cached_tokens`, `reasoning_tokens`). Omitted fields remain `None` and are
    never coerced to `0`.
    """

    input_tokens: int | None = None
    output_tokens: int | None = None
    cached_tokens: int | None = None
    reasoning_tokens: int | None = None

    def __post_init__(self) -> None:
        _validate_consumed_token_count("input_tokens", self.input_tokens)
        _validate_consumed_token_count("output_tokens", self.output_tokens)
        _validate_consumed_token_count("cached_tokens", self.cached_tokens)
        _validate_consumed_token_count("reasoning_tokens", self.reasoning_tokens)


@dataclass(frozen=True)
class ExecutionResult:
    """Execution output, latency, consumed token telemetry, and observed tool calls (`C-01`)."""

    provider_name: str
    model: str
    response_text: str
    finish_reason: str | None
    usage: TokenUsage
    elapsed_ms: float
    tool_calls: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.provider_name.strip():
            raise ValueError("provider_name must be a non-blank string.")
        if not self.model.strip():
            raise ValueError("model must be a non-blank string.")
        if (
            isinstance(self.elapsed_ms, bool)
            or not math.isfinite(self.elapsed_ms)
            or self.elapsed_ms < 0.0
        ):
            raise ValueError("elapsed_ms must be a finite number >= 0.")
        _validate_tool_calls(self.tool_calls)
        object.__setattr__(self, "elapsed_ms", float(self.elapsed_ms))


class ProviderError(Exception):
    """Sanitized error raised on provider transport, auth, or boundary-parsing failure (`C-01`)."""


@runtime_checkable
class Provider(Protocol):
    """Protocol implemented by all three evaluation providers (`C-01`)."""

    def execute(self, request: ExecutionRequest) -> ExecutionResult:
        """Execute one evaluation round or turn for `request` and return its `ExecutionResult`."""
        ...


__all__ = [
    "CONTEXT_TIER_VALUES",
    "REASONING_EFFORT_VALUES",
    "ContextTier",
    "ExecutionRequest",
    "ExecutionResult",
    "Provider",
    "ProviderError",
    "ReasoningEffort",
    "TokenUsage",
]
