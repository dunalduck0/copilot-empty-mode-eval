"""Unit tests for `empty_mode_eval.providers.direct_responses` (`C-03`, `A-03`, `A-04`, `A-05`)."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

import empty_mode_eval.providers.direct_responses as direct_mod
from empty_mode_eval.config import RuntimeConfig
from empty_mode_eval.contracts import (
    ExecutionRequest,
    ExecutionResult,
    Provider,
    ProviderError,
    TokenUsage,
)
from empty_mode_eval.providers.direct_responses import (
    AZURE_AI_SCOPE,
    PROVIDER_NAME,
    DirectResponsesProvider,
)

SYNTHETIC_URL_MARKER = "https://secret-endpoint-marker.openai.azure.com/openai/v1/"
SYNTHETIC_DEPLOYMENT_MARKER = "secret-deployment-marker-gpt-5.6"
SYNTHETIC_TOKEN_MARKER = "eyJ0eXAiOiJKV1QiLCJhbGciOiJSUzI1NiJ9.secret-bearer-token-marker"


def _make_config(
    *,
    deployment: str = "gpt-5.6-luna",
    reasoning_effort: str = "high",
    context_tier: str = "long_context",
    timeout_seconds: float = 45.0,
) -> RuntimeConfig:
    return RuntimeConfig(
        azure_base_url=SYNTHETIC_URL_MARKER,
        azure_deployment=deployment,
        copilot_model=deployment,
        reasoning_effort=reasoning_effort,  # type: ignore[arg-type]
        context_tier=context_tier,  # type: ignore[arg-type]
        timeout_seconds=timeout_seconds,
    )


def _make_request(
    *,
    prompt: str = "Reply with the single word: READY.",
    system_prompt: str | None = "You are a concise assistant.",
    reasoning_effort: str = "high",
    context_tier: str = "long_context",
) -> ExecutionRequest:
    return ExecutionRequest(
        prompt=prompt,
        system_prompt=system_prompt,
        reasoning_effort=reasoning_effort,  # type: ignore[arg-type]
        context_tier=context_tier,  # type: ignore[arg-type]
    )


def test_direct_responses_provider_conforms_to_provider_protocol() -> None:
    """`DirectResponsesProvider` satisfies the `Provider` runtime protocol (`C-01`, `C-03`)."""
    provider = DirectResponsesProvider(_make_config())
    assert isinstance(provider, Provider)
    assert PROVIDER_NAME == "direct_responses"
    assert AZURE_AI_SCOPE == "https://ai.azure.com/.default"


def test_direct_responses_execute_maps_request_and_omits_context_length_parameters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`execute()` authenticates with `DefaultAzureCredential` and sends no context-length param."""
    recorded: dict[str, Any] = {}
    sentinel_credential = object()

    def fake_token_provider() -> str:
        return SYNTHETIC_TOKEN_MARKER

    def fake_default_credential() -> object:
        recorded["credential_created"] = True
        return sentinel_credential

    def fake_get_bearer_token_provider(credential: object, *scopes: str) -> Any:
        recorded["credential"] = credential
        recorded["scopes"] = scopes
        return fake_token_provider

    class FakeResponsesResource:
        def create(self, **kwargs: Any) -> Any:
            recorded["create_kwargs"] = kwargs
            return SimpleNamespace(
                output_text="READY",
                status="completed",
                incomplete_details=None,
                usage=SimpleNamespace(
                    input_tokens=120,
                    output_tokens=30,
                    input_tokens_details=SimpleNamespace(cached_tokens=64),
                    output_tokens_details=SimpleNamespace(reasoning_tokens=12),
                ),
            )

    class FakeOpenAI:
        def __init__(self, **kwargs: Any) -> None:
            recorded["openai_kwargs"] = kwargs
            self.responses = FakeResponsesResource()

    monkeypatch.setattr(direct_mod, "DefaultAzureCredential", fake_default_credential)
    monkeypatch.setattr(direct_mod, "get_bearer_token_provider", fake_get_bearer_token_provider)
    monkeypatch.setattr(direct_mod, "OpenAI", FakeOpenAI)

    config = _make_config(
        deployment="gpt-5.6-luna",
        reasoning_effort="high",
        context_tier="long_context",
        timeout_seconds=45.0,
    )
    request = _make_request(
        prompt="Compute 2 + 2.",
        system_prompt="Answer with digits only.",
        reasoning_effort="high",
        context_tier="long_context",
    )

    provider = DirectResponsesProvider(config)
    result = provider.execute(request)

    assert recorded["credential_created"] is True
    assert recorded["credential"] is sentinel_credential
    assert recorded["scopes"] == ("https://ai.azure.com/.default",)
    assert recorded["openai_kwargs"] == {
        "base_url": SYNTHETIC_URL_MARKER,
        "api_key": fake_token_provider,
        "timeout": 45.0,
    }

    create_kwargs = recorded["create_kwargs"]
    assert create_kwargs == {
        "model": "gpt-5.6-luna",
        "input": "Compute 2 + 2.",
        "instructions": "Answer with digits only.",
        "reasoning": {"effort": "high"},
    }
    for forbidden_key in (
        "context_tier",
        "context_length",
        "context_window",
        "max_context_tokens",
        "max_output_tokens",
        "max_tokens",
        "tools",
        "tool_choice",
    ):
        assert forbidden_key not in create_kwargs

    assert isinstance(result, ExecutionResult)
    assert result.provider_name == "direct_responses"
    assert result.model == "gpt-5.6-luna"
    assert result.response_text == "READY"
    assert result.finish_reason == "completed"
    assert result.elapsed_ms >= 0.0
    assert result.tool_calls == ()
    assert result.usage == TokenUsage(
        input_tokens=120,
        output_tokens=30,
        cached_tokens=64,
        reasoning_tokens=12,
    )


def _stub_credential() -> object:
    return object()


def _stub_token_provider(_credential: object, *_scopes: str) -> Any:
    return lambda: "tok"


def test_direct_responses_execute_extracts_text_from_output_message_blocks_and_incomplete_reason(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When `output_text` is empty, `execute()` reads message blocks and `incomplete_details`."""

    class FakeResponsesResource:
        def create(self, **_kwargs: Any) -> Any:
            return SimpleNamespace(
                output_text="",
                status="incomplete",
                incomplete_details=SimpleNamespace(reason="max_output_tokens"),
                output=[
                    SimpleNamespace(
                        type="message",
                        content=[
                            SimpleNamespace(type="output_text", text="Part 1 "),
                            SimpleNamespace(type="output_text", text="Part 2"),
                        ],
                    )
                ],
                usage=SimpleNamespace(
                    input_tokens=10,
                    output_tokens=5,
                    input_tokens_details=None,
                    output_tokens_details=None,
                ),
            )

    def fake_openai(**_kwargs: Any) -> Any:
        return SimpleNamespace(responses=FakeResponsesResource())

    monkeypatch.setattr(direct_mod, "DefaultAzureCredential", _stub_credential)
    monkeypatch.setattr(direct_mod, "get_bearer_token_provider", _stub_token_provider)
    monkeypatch.setattr(direct_mod, "OpenAI", fake_openai)

    provider = DirectResponsesProvider(_make_config())
    result = provider.execute(_make_request(system_prompt=None))

    assert result.response_text == "Part 1 Part 2"
    assert result.finish_reason == "max_output_tokens"
    assert result.usage == TokenUsage(
        input_tokens=10,
        output_tokens=5,
        cached_tokens=None,
        reasoning_tokens=None,
    )


def test_direct_responses_execute_preserves_none_for_omitted_token_usage_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When `usage` is `None` or omits subfields, `TokenUsage` fields remain `None` (`A-04`)."""

    class FakeResponsesResource:
        def create(self, **_kwargs: Any) -> Any:
            return SimpleNamespace(
                output_text="ok",
                status="completed",
                incomplete_details=None,
                usage=None,
            )

    def fake_openai(**_kwargs: Any) -> Any:
        return SimpleNamespace(responses=FakeResponsesResource())

    monkeypatch.setattr(direct_mod, "DefaultAzureCredential", _stub_credential)
    monkeypatch.setattr(direct_mod, "get_bearer_token_provider", _stub_token_provider)
    monkeypatch.setattr(direct_mod, "OpenAI", fake_openai)

    provider = DirectResponsesProvider(_make_config())
    result = provider.execute(_make_request())

    assert result.usage == TokenUsage(
        input_tokens=None,
        output_tokens=None,
        cached_tokens=None,
        reasoning_tokens=None,
    )


@pytest.mark.parametrize(
    "bad_response",
    [
        None,
        SimpleNamespace(output_text="", output=[], status="completed", usage=None),
        SimpleNamespace(output_text="   \n\t  ", output=[], status="completed", usage=None),
        SimpleNamespace(output_text=12345, output=[], status="completed", usage=None),
        SimpleNamespace(
            output_text=None,
            output=[
                SimpleNamespace(
                    type="message", content=[SimpleNamespace(type="output_text", text=None)]
                )
            ],
            status="completed",
            usage=None,
        ),
    ],
)
def test_direct_responses_execute_rejects_empty_or_missing_response_output(
    monkeypatch: pytest.MonkeyPatch,
    bad_response: Any,
) -> None:
    """Missing, non-string, or blank response output raises sanitized `ProviderError` (`C-03`)."""

    class FakeResponsesResource:
        def create(self, **_kwargs: Any) -> Any:
            return bad_response

    def fake_openai(**_kwargs: Any) -> Any:
        return SimpleNamespace(responses=FakeResponsesResource())

    monkeypatch.setattr(direct_mod, "DefaultAzureCredential", _stub_credential)
    monkeypatch.setattr(direct_mod, "get_bearer_token_provider", _stub_token_provider)
    monkeypatch.setattr(direct_mod, "OpenAI", fake_openai)

    config = _make_config(deployment=SYNTHETIC_DEPLOYMENT_MARKER)
    provider = DirectResponsesProvider(config)

    with pytest.raises(ProviderError) as exc_info:
        provider.execute(_make_request())

    err_text = str(exc_info.value)
    assert SYNTHETIC_URL_MARKER not in err_text
    assert SYNTHETIC_DEPLOYMENT_MARKER not in err_text
    assert exc_info.value.__cause__ is None
    assert exc_info.value.__context__ is None


@pytest.mark.parametrize(
    "bad_usage",
    [
        "invalid-usage-string-marker",
        123,
        SimpleNamespace(
            input_tokens=-1,
            output_tokens=10,
            input_tokens_details=None,
            output_tokens_details=None,
        ),
        SimpleNamespace(
            input_tokens=True,
            output_tokens=10,
            input_tokens_details=None,
            output_tokens_details=None,
        ),
        SimpleNamespace(
            input_tokens=10,
            output_tokens="10",
            input_tokens_details=None,
            output_tokens_details=None,
        ),
        SimpleNamespace(
            input_tokens=10,
            output_tokens=10,
            input_tokens_details=SimpleNamespace(cached_tokens=-5),
            output_tokens_details=None,
        ),
        SimpleNamespace(
            input_tokens=10,
            output_tokens=10,
            input_tokens_details=None,
            output_tokens_details=SimpleNamespace(reasoning_tokens=False),
        ),
        SimpleNamespace(
            input_tokens=10,
            output_tokens=10,
            input_tokens_details="corrupt-details",
            output_tokens_details=None,
        ),
    ],
)
def test_direct_responses_execute_rejects_malformed_usage_payload(
    monkeypatch: pytest.MonkeyPatch,
    bad_usage: Any,
) -> None:
    """Malformed, negative, or boolean token usage raises sanitized `ProviderError` (`A-04`)."""

    class FakeResponsesResource:
        def create(self, **_kwargs: Any) -> Any:
            return SimpleNamespace(
                output_text="ok",
                status="completed",
                incomplete_details=None,
                usage=bad_usage,
            )

    def fake_openai(**_kwargs: Any) -> Any:
        return SimpleNamespace(responses=FakeResponsesResource())

    monkeypatch.setattr(direct_mod, "DefaultAzureCredential", _stub_credential)
    monkeypatch.setattr(direct_mod, "get_bearer_token_provider", _stub_token_provider)
    monkeypatch.setattr(direct_mod, "OpenAI", fake_openai)

    config = _make_config(deployment=SYNTHETIC_DEPLOYMENT_MARKER)
    provider = DirectResponsesProvider(config)

    with pytest.raises(ProviderError) as exc_info:
        provider.execute(_make_request())

    err_text = str(exc_info.value)
    assert "invalid-usage-string-marker" not in err_text
    assert SYNTHETIC_URL_MARKER not in err_text
    assert SYNTHETIC_DEPLOYMENT_MARKER not in err_text
    assert exc_info.value.__cause__ is None
    assert exc_info.value.__context__ is None


@pytest.mark.parametrize("failure_stage", ["credential", "token_provider", "client_init", "create"])
def test_direct_responses_execute_sanitizes_transport_and_auth_exceptions(
    monkeypatch: pytest.MonkeyPatch,
    failure_stage: str,
) -> None:
    """Transport/auth exceptions raise `ProviderError` without leaking secrets (`A-05`)."""
    raw_secret_message = (
        f"Failed calling {SYNTHETIC_URL_MARKER} deployment={SYNTHETIC_DEPLOYMENT_MARKER} "
        f"Authorization: Bearer {SYNTHETIC_TOKEN_MARKER}"
    )

    def failing_callable(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError(raw_secret_message)

    if failure_stage == "credential":
        monkeypatch.setattr(direct_mod, "DefaultAzureCredential", failing_callable)
    else:
        monkeypatch.setattr(direct_mod, "DefaultAzureCredential", _stub_credential)

    if failure_stage == "token_provider":
        monkeypatch.setattr(direct_mod, "get_bearer_token_provider", failing_callable)
    else:
        monkeypatch.setattr(direct_mod, "get_bearer_token_provider", _stub_token_provider)

    if failure_stage == "client_init":
        monkeypatch.setattr(direct_mod, "OpenAI", failing_callable)
    elif failure_stage == "create":

        class FailingResponsesResource:
            def create(self, **_kwargs: Any) -> Any:
                raise RuntimeError(raw_secret_message)

        def fake_failing_openai(**_kwargs: Any) -> Any:
            return SimpleNamespace(responses=FailingResponsesResource())

        monkeypatch.setattr(direct_mod, "OpenAI", fake_failing_openai)

    config = _make_config(deployment=SYNTHETIC_DEPLOYMENT_MARKER)
    provider = DirectResponsesProvider(config)

    with pytest.raises(ProviderError) as exc_info:
        provider.execute(_make_request())

    err_text = str(exc_info.value)
    err_repr = repr(exc_info.value)
    for forbidden in (
        SYNTHETIC_URL_MARKER,
        "secret-endpoint-marker",
        SYNTHETIC_DEPLOYMENT_MARKER,
        SYNTHETIC_TOKEN_MARKER,
        "secret-bearer-token-marker",
    ):
        assert forbidden not in err_text
        assert forbidden not in err_repr
    assert exc_info.value.__cause__ is None
    assert exc_info.value.__context__ is None
