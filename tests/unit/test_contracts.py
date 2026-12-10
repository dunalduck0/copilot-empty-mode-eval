"""Unit tests for `empty_mode_eval.contracts` (`C-01`, `A-04`)."""

from __future__ import annotations

import math
from dataclasses import FrozenInstanceError, fields

import pytest

from empty_mode_eval.contracts import (
    CONTEXT_TIER_VALUES,
    REASONING_EFFORT_VALUES,
    ContextTier,
    ExecutionRequest,
    ExecutionResult,
    Provider,
    ProviderError,
    ReasoningEffort,
    TokenUsage,
)


def test_reasoning_effort_and_context_tier_literals_match_contract() -> None:
    """`ReasoningEffort` and `ContextTier` expose the exact contract literal values."""
    assert REASONING_EFFORT_VALUES == (
        "none",
        "minimal",
        "low",
        "medium",
        "high",
        "xhigh",
    )
    assert CONTEXT_TIER_VALUES == ("default", "long_context")


def test_execution_request_constructs_and_freezes_fields() -> None:
    """Valid `ExecutionRequest` instances construct immutably (`C-01`)."""
    request = ExecutionRequest(
        prompt="Summarize the invariant.",
        system_prompt="You are a concise evaluator.",
        reasoning_effort="medium",
        context_tier="default",
    )
    assert request.prompt == "Summarize the invariant."
    assert request.system_prompt == "You are a concise evaluator."
    assert request.reasoning_effort == "medium"
    assert request.context_tier == "default"

    with pytest.raises(FrozenInstanceError):
        request.prompt = "mutated"  # type: ignore[misc]


@pytest.mark.parametrize("bad_prompt", ["", "   ", "\n\t"])
def test_execution_request_rejects_blank_prompt(bad_prompt: str) -> None:
    """Blank or whitespace-only prompts raise `ValueError` (`C-01`)."""
    with pytest.raises(ValueError, match="prompt"):
        ExecutionRequest(
            prompt=bad_prompt,
            system_prompt=None,
            reasoning_effort="low",
            context_tier="default",
        )


def test_execution_request_rejects_invalid_reasoning_effort_or_context_tier() -> None:
    """Invalid runtime `reasoning_effort` or `context_tier` values raise `ValueError`."""
    with pytest.raises(ValueError, match="reasoning_effort"):
        ExecutionRequest(
            prompt="Valid prompt",
            system_prompt=None,
            reasoning_effort="invalid",  # type: ignore[arg-type]
            context_tier="default",
        )

    with pytest.raises(ValueError, match="context_tier"):
        ExecutionRequest(
            prompt="Valid prompt",
            system_prompt=None,
            reasoning_effort="low",
            context_tier="invalid",  # type: ignore[arg-type]
        )


def test_token_usage_contains_only_consumed_fields_and_preserves_none() -> None:
    """`TokenUsage` has only the 4 consumed token fields and preserves `None` (`A-04`)."""
    field_names = tuple(f.name for f in fields(TokenUsage))
    assert field_names == (
        "input_tokens",
        "output_tokens",
        "cached_tokens",
        "reasoning_tokens",
    )

    default_usage = TokenUsage()
    assert default_usage.input_tokens is None
    assert default_usage.output_tokens is None
    assert default_usage.cached_tokens is None
    assert default_usage.reasoning_tokens is None

    partial_usage = TokenUsage(input_tokens=42, output_tokens=17)
    assert partial_usage.input_tokens == 42
    assert partial_usage.output_tokens == 17
    assert partial_usage.cached_tokens is None
    assert partial_usage.reasoning_tokens is None

    zero_usage = TokenUsage(
        input_tokens=0,
        output_tokens=0,
        cached_tokens=0,
        reasoning_tokens=0,
    )
    assert zero_usage.input_tokens == 0
    assert zero_usage.output_tokens == 0
    assert zero_usage.cached_tokens == 0
    assert zero_usage.reasoning_tokens == 0

    with pytest.raises(FrozenInstanceError):
        partial_usage.input_tokens = 99  # type: ignore[misc]


@pytest.mark.parametrize(
    "field_name",
    ["input_tokens", "output_tokens", "cached_tokens", "reasoning_tokens"],
)
@pytest.mark.parametrize("bad_value", [-1, -100, True, False, "10", 1.5])
def test_token_usage_rejects_negative_boolean_or_non_int_values(
    field_name: str,
    bad_value: object,
) -> None:
    """Negative, boolean, or non-integer token counts raise `ValueError` (`C-01`, `A-04`)."""
    kwargs: dict[str, object] = {field_name: bad_value}
    with pytest.raises(ValueError, match=field_name):
        TokenUsage(**kwargs)  # type: ignore[arg-type]


def test_execution_result_constructs_and_freezes_fields() -> None:
    """Valid `ExecutionResult` instances construct immutably with default `tool_calls` (`C-01`)."""
    usage = TokenUsage(input_tokens=12, output_tokens=8, cached_tokens=4, reasoning_tokens=2)
    result = ExecutionResult(
        provider_name="direct_responses",
        model="gpt-5.6-luna",
        response_text="4",
        finish_reason="completed",
        usage=usage,
        elapsed_ms=123.45,
    )
    assert result.provider_name == "direct_responses"
    assert result.model == "gpt-5.6-luna"
    assert result.response_text == "4"
    assert result.finish_reason == "completed"
    assert result.usage == usage
    assert result.elapsed_ms == 123.45
    assert result.tool_calls == ()

    with pytest.raises(FrozenInstanceError):
        result.response_text = "changed"  # type: ignore[misc]


def test_execution_result_accepts_and_freezes_observed_tool_calls() -> None:
    """`ExecutionResult.tool_calls` preserves ordered non-blank tool names immutably (`A-04`)."""
    result = ExecutionResult(
        provider_name="copilot_default",
        model="gpt-5.6-luna",
        response_text="inspected workspace",
        finish_reason="completed",
        usage=TokenUsage(input_tokens=20, output_tokens=10),
        elapsed_ms=42.0,
        tool_calls=("list_dir", "read_file", "list_dir"),
    )
    assert result.tool_calls == ("list_dir", "read_file", "list_dir")

    with pytest.raises(FrozenInstanceError):
        result.tool_calls = ()  # type: ignore[misc]


@pytest.mark.parametrize(
    "bad_tool_calls",
    [
        ["list_dir"],
        {"list_dir"},
        "list_dir",
        None,
        123,
    ],
)
def test_execution_result_rejects_non_tuple_tool_calls(bad_tool_calls: object) -> None:
    """Non-tuple `tool_calls` values raise `ValueError` (`C-01`, `A-04`)."""
    with pytest.raises(ValueError, match="tool_calls"):
        ExecutionResult(
            provider_name="copilot_default",
            model="gpt-5.6-luna",
            response_text="ok",
            finish_reason=None,
            usage=TokenUsage(),
            elapsed_ms=1.0,
            tool_calls=bad_tool_calls,  # type: ignore[arg-type]
        )


@pytest.mark.parametrize(
    "bad_tool_calls",
    [
        ("",),
        ("   ",),
        ("\n\t",),
        ("read_file", "   "),
        (123,),
        (None,),
        (True,),
        ("read_file", 42),
    ],
)
def test_execution_result_rejects_blank_or_non_string_tool_calls(
    bad_tool_calls: tuple[object, ...],
) -> None:
    """Blank or non-string entries inside `tool_calls` raise `ValueError` (`C-01`, `A-04`)."""
    with pytest.raises(ValueError, match="tool_calls"):
        ExecutionResult(
            provider_name="copilot_default",
            model="gpt-5.6-luna",
            response_text="ok",
            finish_reason=None,
            usage=TokenUsage(),
            elapsed_ms=1.0,
            tool_calls=bad_tool_calls,  # type: ignore[arg-type]
        )


@pytest.mark.parametrize("bad_provider", ["", "   "])
def test_execution_result_rejects_blank_provider_name(bad_provider: str) -> None:
    """Blank `provider_name` raises `ValueError` (`C-01`)."""
    with pytest.raises(ValueError, match="provider_name"):
        ExecutionResult(
            provider_name=bad_provider,
            model="gpt-5.6-luna",
            response_text="ok",
            finish_reason=None,
            usage=TokenUsage(),
            elapsed_ms=1.0,
        )


@pytest.mark.parametrize("bad_model", ["", "   "])
def test_execution_result_rejects_blank_model(bad_model: str) -> None:
    """Blank `model` raises `ValueError` (`C-01`)."""
    with pytest.raises(ValueError, match="model"):
        ExecutionResult(
            provider_name="copilot_empty",
            model=bad_model,
            response_text="ok",
            finish_reason=None,
            usage=TokenUsage(),
            elapsed_ms=1.0,
        )


@pytest.mark.parametrize("bad_elapsed", [-0.001, -10.0, math.nan, math.inf, -math.inf, True])
def test_execution_result_rejects_negative_non_finite_or_bool_elapsed_ms(
    bad_elapsed: float,
) -> None:
    """Negative, non-finite, or boolean `elapsed_ms` raises `ValueError` (`C-01`)."""
    with pytest.raises(ValueError, match="elapsed_ms"):
        ExecutionResult(
            provider_name="copilot_empty",
            model="gpt-5.6-luna",
            response_text="ok",
            finish_reason=None,
            usage=TokenUsage(),
            elapsed_ms=bad_elapsed,
        )


def test_provider_protocol_and_provider_error_contract() -> None:
    """`Provider` protocol matches a conforming adapter and `ProviderError` is an Exception."""

    class DummyProvider:
        def execute(self, request: ExecutionRequest) -> ExecutionResult:
            effort: ReasoningEffort = request.reasoning_effort
            tier: ContextTier = request.context_tier
            return ExecutionResult(
                provider_name="dummy",
                model=f"model-{effort}-{tier}",
                response_text=request.prompt,
                finish_reason="stop",
                usage=TokenUsage(input_tokens=1, output_tokens=1),
                elapsed_ms=0.0,
            )

    provider: Provider = DummyProvider()
    assert isinstance(provider, Provider)

    req = ExecutionRequest(
        prompt="ping",
        system_prompt=None,
        reasoning_effort="none",
        context_tier="long_context",
    )
    res = provider.execute(req)
    assert res.response_text == "ping"
    assert res.elapsed_ms == 0.0

    err = ProviderError("sanitized failure")
    assert isinstance(err, Exception)
    assert str(err) == "sanitized failure"
