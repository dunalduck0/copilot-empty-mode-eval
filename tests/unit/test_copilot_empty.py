"""Unit tests for `empty_mode_eval.providers.copilot_empty` (`C-04`, `A-03`, `A-04`, `A-05`)."""

from __future__ import annotations

from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest
from copilot import ToolSet
from copilot.session_events import (
    AssistantMessageData,
    AssistantUsageData,
    SessionErrorData,
    SessionEventType,
    ToolExecutionStartData,
    UserMessageData,
)

import empty_mode_eval.providers.copilot_empty as copilot_mod
from empty_mode_eval.config import RuntimeConfig
from empty_mode_eval.contracts import (
    ExecutionRequest,
    ExecutionResult,
    Provider,
    ProviderError,
    TokenUsage,
)
from empty_mode_eval.providers.copilot_empty import PROVIDER_NAME, CopilotEmptyProvider

SYNTHETIC_URL_MARKER = "https://secret-endpoint-marker.openai.azure.com/openai/v1/"
SYNTHETIC_DEPLOYMENT_MARKER = "secret-deployment-marker-gpt-5.6"
SYNTHETIC_TOKEN_MARKER = "ghu_secret_github_token_marker_1234567890"


def _make_config(
    *,
    model: str = "gpt-5.6-luna",
    reasoning_effort: str = "high",
    context_tier: str = "long_context",
    timeout_seconds: float = 45.0,
) -> RuntimeConfig:
    return RuntimeConfig(
        azure_base_url=SYNTHETIC_URL_MARKER,
        azure_deployment=model,
        copilot_model=model,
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


def test_copilot_empty_provider_conforms_to_provider_protocol() -> None:
    """`CopilotEmptyProvider` satisfies the `Provider` runtime protocol (`C-01`, `C-04`)."""
    provider = CopilotEmptyProvider(_make_config())
    assert isinstance(provider, Provider)
    assert PROVIDER_NAME == "copilot_empty"


def test_copilot_empty_execute_uses_builtin_endpoint_empty_mode_and_zero_tools(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`execute()` configures `mode='empty'`, built-in CAPI, 0 tools, and no BYOK (`A-03`)."""
    recorded: dict[str, Any] = {}

    class FakeSession:
        def __init__(self) -> None:
            self._handlers: list[Callable[[Any], None]] = []

        def on(self, handler: Callable[[Any], None]) -> Callable[[], None]:
            self._handlers.append(handler)
            return lambda: None

        async def send_and_wait(self, prompt: str, *, timeout: float = 60.0) -> Any:
            recorded["send_prompt"] = prompt
            recorded["send_timeout"] = timeout
            usage_event = SimpleNamespace(
                data=SimpleNamespace(
                    input_tokens=95,
                    output_tokens=24,
                    cache_read_tokens=40,
                    reasoning_tokens=9,
                    finish_reason="stop",
                )
            )
            message_event = SimpleNamespace(
                data=SimpleNamespace(
                    content="READY",
                    output_tokens=24,
                )
            )
            for handler in list(self._handlers):
                handler(usage_event)
                handler(message_event)
            return message_event

        async def disconnect(self) -> None:
            recorded["session_disconnected"] = True

    class FakeCopilotClient:
        def __init__(self, **kwargs: Any) -> None:
            recorded["client_kwargs"] = kwargs

        async def start(self) -> None:
            recorded["client_started"] = True

        async def stop(self) -> None:
            recorded["client_stopped"] = True

        async def __aenter__(self) -> FakeCopilotClient:
            await self.start()
            return self

        async def __aexit__(self, *_args: object) -> None:
            await self.stop()

        async def create_session(self, **kwargs: Any) -> FakeSession:
            recorded["session_kwargs"] = kwargs
            return FakeSession()

    monkeypatch.setattr(copilot_mod, "CopilotClient", FakeCopilotClient)

    config = _make_config(
        model="gpt-5.6-luna",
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

    provider = CopilotEmptyProvider(config)
    result = provider.execute(request)

    client_kwargs = recorded["client_kwargs"]
    assert client_kwargs["mode"] == "empty"
    assert client_kwargs["github"] == {"use_logged_in_user": True}
    assert "models" not in client_kwargs

    session_kwargs = recorded["session_kwargs"]
    assert session_kwargs["model"] == "gpt-5.6-luna"
    assert session_kwargs["github"] == {"capi": {"enabled": True}}
    assert session_kwargs["system_message"] == {
        "mode": "replace",
        "content": "Answer with digits only.",
    }

    tools_opt = session_kwargs["tools"]
    assert isinstance(tools_opt["available_tools"], ToolSet)
    assert len(tools_opt["available_tools"]) == 0
    assert tools_opt["available_tools"].to_list() == []
    assert tools_opt.get("definitions", []) == []

    inference_opt = session_kwargs["inference"]
    assert inference_opt["reasoning_effort"] == "high"
    assert inference_opt["context_tier"] == "long_context"
    assert "providers" not in inference_opt
    assert "default_provider" not in inference_opt
    assert "models" not in inference_opt

    assert recorded["send_prompt"] == "Compute 2 + 2."
    assert recorded["send_timeout"] == 45.0
    assert recorded.get("session_disconnected") is True
    assert recorded.get("client_stopped") is True

    assert isinstance(result, ExecutionResult)
    assert result.provider_name == "copilot_empty"
    assert result.model == "gpt-5.6-luna"
    assert result.response_text == "READY"
    assert result.finish_reason == "stop"
    assert result.elapsed_ms >= 0.0
    assert result.tool_calls == ()
    assert result.usage == TokenUsage(
        input_tokens=95,
        output_tokens=24,
        cached_tokens=40,
        reasoning_tokens=9,
    )


def test_copilot_empty_execute_replaces_none_system_prompt_and_preserves_none_usage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`system_prompt=None` uses `content=''` and omitted token fields stay `None` (`A-04`)."""
    recorded: dict[str, Any] = {}

    class FakeSession:
        def on(self, _handler: Callable[[Any], None]) -> Callable[[], None]:
            return lambda: None

        async def send_and_wait(self, _prompt: str, *, timeout: float = 60.0) -> Any:
            _ = timeout
            return SimpleNamespace(
                data=SimpleNamespace(
                    content="pong",
                    output_tokens=None,
                )
            )

        async def disconnect(self) -> None:
            return None

    class FakeCopilotClient:
        def __init__(self, **_kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> FakeCopilotClient:
            return self

        async def __aexit__(self, *_args: object) -> None:
            return None

        async def create_session(self, **kwargs: Any) -> FakeSession:
            recorded["session_kwargs"] = kwargs
            return FakeSession()

    monkeypatch.setattr(copilot_mod, "CopilotClient", FakeCopilotClient)

    provider = CopilotEmptyProvider(_make_config())
    result = provider.execute(_make_request(system_prompt=None))

    assert recorded["session_kwargs"]["system_message"] == {
        "mode": "replace",
        "content": "",
    }
    assert result.response_text == "pong"
    assert result.finish_reason is None
    assert result.usage == TokenUsage(
        input_tokens=None,
        output_tokens=None,
        cached_tokens=None,
        reasoning_tokens=None,
    )


@pytest.mark.parametrize(
    "bad_reply",
    [
        None,
        SimpleNamespace(data=None),
        SimpleNamespace(data=SimpleNamespace(content="", output_tokens=None)),
        SimpleNamespace(data=SimpleNamespace(content="   \n  ", output_tokens=None)),
        SimpleNamespace(data=SimpleNamespace(content=123, output_tokens=None)),
    ],
)
def test_copilot_empty_execute_rejects_missing_or_empty_assistant_response(
    monkeypatch: pytest.MonkeyPatch,
    bad_reply: Any,
) -> None:
    """Missing, blank, or non-string assistant message raises sanitized `ProviderError` (`C-04`)."""

    class FakeSession:
        def on(self, _handler: Callable[[Any], None]) -> Callable[[], None]:
            return lambda: None

        async def send_and_wait(self, _prompt: str, *, timeout: float = 60.0) -> Any:
            _ = timeout
            return bad_reply

        async def disconnect(self) -> None:
            return None

    class FakeCopilotClient:
        def __init__(self, **_kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> FakeCopilotClient:
            return self

        async def __aexit__(self, *_args: object) -> None:
            return None

        async def create_session(self, **_kwargs: Any) -> FakeSession:
            return FakeSession()

    monkeypatch.setattr(copilot_mod, "CopilotClient", FakeCopilotClient)

    config = _make_config(model=SYNTHETIC_DEPLOYMENT_MARKER)
    provider = CopilotEmptyProvider(config)

    with pytest.raises(ProviderError) as exc_info:
        provider.execute(_make_request())

    err_text = str(exc_info.value)
    assert SYNTHETIC_URL_MARKER not in err_text
    assert SYNTHETIC_DEPLOYMENT_MARKER not in err_text
    assert exc_info.value.__cause__ is None
    assert exc_info.value.__context__ is None


@pytest.mark.parametrize(
    "bad_usage_data",
    [
        SimpleNamespace(
            input_tokens=-1,
            output_tokens=10,
            cache_read_tokens=0,
            reasoning_tokens=0,
            finish_reason="stop",
        ),
        SimpleNamespace(
            input_tokens=True,
            output_tokens=10,
            cache_read_tokens=0,
            reasoning_tokens=0,
            finish_reason="stop",
        ),
        SimpleNamespace(
            input_tokens=10,
            output_tokens="20",
            cache_read_tokens=0,
            reasoning_tokens=0,
            finish_reason="stop",
        ),
        SimpleNamespace(
            input_tokens=10,
            output_tokens=20,
            cache_read_tokens=-4,
            reasoning_tokens=0,
            finish_reason="stop",
        ),
        SimpleNamespace(
            input_tokens=10,
            output_tokens=20,
            cache_read_tokens=0,
            reasoning_tokens=False,
            finish_reason="stop",
        ),
        SimpleNamespace(
            input_tokens=10,
            output_tokens=20,
            cache_read_tokens=0,
            reasoning_tokens=0,
            finish_reason=999,
        ),
    ],
)
def test_copilot_empty_execute_rejects_malformed_usage_telemetry(
    monkeypatch: pytest.MonkeyPatch,
    bad_usage_data: Any,
) -> None:
    """Negative, boolean, or non-integer Copilot usage telemetry raises `ProviderError` (`A-04`)."""

    class FakeSession:
        def __init__(self) -> None:
            self._handlers: list[Callable[[Any], None]] = []

        def on(self, handler: Callable[[Any], None]) -> Callable[[], None]:
            self._handlers.append(handler)
            return lambda: None

        async def send_and_wait(self, _prompt: str, *, timeout: float = 60.0) -> Any:
            _ = timeout
            for handler in list(self._handlers):
                handler(SimpleNamespace(data=bad_usage_data))
            return SimpleNamespace(data=SimpleNamespace(content="READY", output_tokens=None))

        async def disconnect(self) -> None:
            return None

    class FakeCopilotClient:
        def __init__(self, **_kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> FakeCopilotClient:
            return self

        async def __aexit__(self, *_args: object) -> None:
            return None

        async def create_session(self, **_kwargs: Any) -> FakeSession:
            return FakeSession()

    monkeypatch.setattr(copilot_mod, "CopilotClient", FakeCopilotClient)

    config = _make_config(model=SYNTHETIC_DEPLOYMENT_MARKER)
    provider = CopilotEmptyProvider(config)

    with pytest.raises(ProviderError) as exc_info:
        provider.execute(_make_request())

    err_text = str(exc_info.value)
    assert SYNTHETIC_URL_MARKER not in err_text
    assert SYNTHETIC_DEPLOYMENT_MARKER not in err_text
    assert exc_info.value.__cause__ is None
    assert exc_info.value.__context__ is None


@pytest.mark.parametrize("failure_stage", ["client_init", "create_session", "send_and_wait"])
def test_copilot_empty_execute_sanitizes_sdk_and_auth_exceptions_without_fallback(
    monkeypatch: pytest.MonkeyPatch,
    failure_stage: str,
) -> None:
    """SDK/auth exceptions raise sanitized `ProviderError` without leaking secrets (`A-05`)."""
    raw_secret_message = (
        f"Copilot CAPI error model={SYNTHETIC_DEPLOYMENT_MARKER} "
        f"url={SYNTHETIC_URL_MARKER} token={SYNTHETIC_TOKEN_MARKER}"
    )

    class FailingSession:
        def on(self, _handler: Callable[[Any], None]) -> Callable[[], None]:
            return lambda: None

        async def send_and_wait(self, _prompt: str, *, timeout: float = 60.0) -> Any:
            _ = timeout
            raise RuntimeError(raw_secret_message)

        async def disconnect(self) -> None:
            return None

    class FakeCopilotClient:
        def __init__(self, **_kwargs: Any) -> None:
            if failure_stage == "client_init":
                raise RuntimeError(raw_secret_message)

        async def __aenter__(self) -> FakeCopilotClient:
            return self

        async def __aexit__(self, *_args: object) -> None:
            return None

        async def create_session(self, **_kwargs: Any) -> FailingSession:
            if failure_stage == "create_session":
                raise RuntimeError(raw_secret_message)
            return FailingSession()

    monkeypatch.setattr(copilot_mod, "CopilotClient", FakeCopilotClient)

    config = _make_config(model=SYNTHETIC_DEPLOYMENT_MARKER)
    provider = CopilotEmptyProvider(config)

    with pytest.raises(ProviderError) as exc_info:
        provider.execute(_make_request())

    err_text = str(exc_info.value)
    err_repr = repr(exc_info.value)
    for forbidden in (
        SYNTHETIC_URL_MARKER,
        "secret-endpoint-marker",
        SYNTHETIC_DEPLOYMENT_MARKER,
        SYNTHETIC_TOKEN_MARKER,
        "ghu_secret_github_token_marker",
    ):
        assert forbidden not in err_text
        assert forbidden not in err_repr
    assert exc_info.value.__cause__ is None
    assert exc_info.value.__context__ is None


def test_copilot_empty_execute_parses_typed_sdk_session_event_dataclasses_and_session_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Typed `AssistantUsageData`, `AssistantMessageData`, and `SessionErrorData` work (`C-04`)."""

    class TypedEventSession:
        def __init__(self, *, emit_error_only: bool) -> None:
            self._emit_error_only = emit_error_only
            self._handlers: list[Callable[[Any], None]] = []

        def on(self, handler: Callable[[Any], None]) -> Callable[[], None]:
            self._handlers.append(handler)
            return lambda: None

        async def send_and_wait(self, _prompt: str, *, timeout: float = 60.0) -> Any:
            _ = timeout
            if self._emit_error_only:
                err_event = SimpleNamespace(
                    data=SessionErrorData(
                        error_type="auth",
                        message=f"Failed with {SYNTHETIC_TOKEN_MARKER}",
                    )
                )
                for handler in list(self._handlers):
                    handler(err_event)
                return None

            usage_event = SimpleNamespace(
                data=AssistantUsageData(
                    model="gpt-5.6-luna",
                    input_tokens=64,
                    output_tokens=16,
                    cache_read_tokens=32,
                    reasoning_tokens=None,
                    finish_reason="stop",
                )
            )
            msg_event = SimpleNamespace(
                data=AssistantMessageData(
                    content="Typed event response",
                    message_id="msg-001",
                    output_tokens=16,
                )
            )
            for handler in list(self._handlers):
                handler(usage_event)
                handler(msg_event)
            return msg_event

        async def disconnect(self) -> None:
            return None

    emit_error_flag = False

    class FakeCopilotClient:
        def __init__(self, **_kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> FakeCopilotClient:
            return self

        async def __aexit__(self, *_args: object) -> None:
            return None

        async def create_session(self, **_kwargs: Any) -> TypedEventSession:
            return TypedEventSession(emit_error_only=emit_error_flag)

    monkeypatch.setattr(copilot_mod, "CopilotClient", FakeCopilotClient)

    provider = CopilotEmptyProvider(_make_config())
    ok_result = provider.execute(_make_request())
    assert ok_result.response_text == "Typed event response"
    assert ok_result.finish_reason == "stop"
    assert ok_result.usage == TokenUsage(
        input_tokens=64,
        output_tokens=16,
        cached_tokens=32,
        reasoning_tokens=None,
    )

    emit_error_flag = True
    with pytest.raises(ProviderError) as exc_info:
        provider.execute(_make_request())
    assert SYNTHETIC_TOKEN_MARKER not in str(exc_info.value)
    assert exc_info.value.__cause__ is None
    assert exc_info.value.__context__ is None


@pytest.mark.parametrize(
    "user_event",
    [
        SimpleNamespace(
            type=SessionEventType.USER_MESSAGE,
            data=UserMessageData(content="User prompt that must never be returned as reply."),
        ),
        SimpleNamespace(
            type="user.message",
            data=SimpleNamespace(content="Untyped user prompt event."),
        ),
    ],
)
def test_copilot_empty_execute_ignores_user_message_events_when_assistant_reply_is_missing(
    monkeypatch: pytest.MonkeyPatch,
    user_event: Any,
) -> None:
    """Preceding `user.message` events are never returned as assistant answers (`C-04`)."""

    class UserEventOnlySession:
        def __init__(self) -> None:
            self._handlers: list[Callable[[Any], None]] = []

        def on(self, handler: Callable[[Any], None]) -> Callable[[], None]:
            self._handlers.append(handler)
            return lambda: None

        async def send_and_wait(self, _prompt: str, *, timeout: float = 60.0) -> Any:
            _ = timeout
            for handler in list(self._handlers):
                handler(user_event)
            return SimpleNamespace(data=AssistantMessageData(content="   ", message_id="msg-blank"))

        async def disconnect(self) -> None:
            return None

    class FakeCopilotClient:
        def __init__(self, **_kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> FakeCopilotClient:
            return self

        async def __aexit__(self, *_args: object) -> None:
            return None

        async def create_session(self, **_kwargs: Any) -> UserEventOnlySession:
            return UserEventOnlySession()

    monkeypatch.setattr(copilot_mod, "CopilotClient", FakeCopilotClient)

    provider = CopilotEmptyProvider(_make_config())
    with pytest.raises(ProviderError) as exc_info:
        provider.execute(_make_request())
    assert "User prompt" not in str(exc_info.value)
    assert "Untyped user prompt" not in str(exc_info.value)


def test_copilot_empty_execute_rejects_session_error_even_when_assistant_message_was_emitted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Recorded `session.error` raises `ProviderError` even if assistant text arrived (`C-04`)."""

    class PartialThenErrorSession:
        def __init__(self) -> None:
            self._handlers: list[Callable[[Any], None]] = []

        def on(self, handler: Callable[[Any], None]) -> Callable[[], None]:
            self._handlers.append(handler)
            return lambda: None

        async def send_and_wait(self, _prompt: str, *, timeout: float = 60.0) -> Any:
            _ = timeout
            msg_event = SimpleNamespace(
                type=SessionEventType.ASSISTANT_MESSAGE,
                data=AssistantMessageData(
                    content="Partial assistant text before error",
                    message_id="msg-partial",
                    output_tokens=8,
                ),
            )
            err_event = SimpleNamespace(
                type=SessionEventType.SESSION_ERROR,
                data=SessionErrorData(
                    error_type="runtime",
                    message=f"Turn aborted with {SYNTHETIC_TOKEN_MARKER}",
                ),
            )
            for handler in list(self._handlers):
                handler(msg_event)
                handler(err_event)
            return msg_event

        async def disconnect(self) -> None:
            return None

    class FakeCopilotClient:
        def __init__(self, **_kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> FakeCopilotClient:
            return self

        async def __aexit__(self, *_args: object) -> None:
            return None

        async def create_session(self, **_kwargs: Any) -> PartialThenErrorSession:
            return PartialThenErrorSession()

    monkeypatch.setattr(copilot_mod, "CopilotClient", FakeCopilotClient)

    provider = CopilotEmptyProvider(_make_config(model=SYNTHETIC_DEPLOYMENT_MARKER))
    with pytest.raises(ProviderError) as exc_info:
        provider.execute(_make_request())

    err_text = str(exc_info.value)
    assert "session error" in err_text.lower()
    assert SYNTHETIC_TOKEN_MARKER not in err_text
    assert SYNTHETIC_DEPLOYMENT_MARKER not in err_text
    assert exc_info.value.__cause__ is None
    assert exc_info.value.__context__ is None


def test_copilot_empty_execute_records_observed_tool_call_events_in_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`CopilotEmptyProvider` observes and records `tool.execution_start` events (`C-04`)."""

    class UnexpectedToolSession:
        def __init__(self) -> None:
            self._handlers: list[Callable[[Any], None]] = []

        def on(self, handler: Callable[[Any], None]) -> Callable[[], None]:
            self._handlers.append(handler)
            return lambda: None

        async def send_and_wait(self, _prompt: str, *, timeout: float = 60.0) -> Any:
            _ = timeout
            events = [
                SimpleNamespace(
                    type=SessionEventType.TOOL_EXECUTION_START,
                    data=ToolExecutionStartData(tool_call_id="call-1", tool_name="glob"),
                ),
                SimpleNamespace(
                    type="tool.execution_start",
                    data=SimpleNamespace(tool_name="view"),
                ),
                SimpleNamespace(
                    type=SessionEventType.ASSISTANT_MESSAGE,
                    data=AssistantMessageData(content="Observed tools.", message_id="msg-1"),
                ),
            ]
            for event in events:
                for handler in list(self._handlers):
                    handler(event)
            return events[-1]

        async def disconnect(self) -> None:
            return None

    class FakeCopilotClient:
        def __init__(self, **_kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> FakeCopilotClient:
            return self

        async def __aexit__(self, *_args: object) -> None:
            return None

        async def create_session(self, **_kwargs: Any) -> UnexpectedToolSession:
            return UnexpectedToolSession()

    monkeypatch.setattr(copilot_mod, "CopilotClient", FakeCopilotClient)

    provider = CopilotEmptyProvider(_make_config())
    result = provider.execute(_make_request())

    assert result.tool_calls == ("glob", "view")


@pytest.mark.parametrize(
    "bad_tool_event",
    [
        SimpleNamespace(
            type=SessionEventType.TOOL_EXECUTION_START,
            data=SimpleNamespace(tool_name=""),
        ),
        SimpleNamespace(
            type=SessionEventType.TOOL_EXECUTION_START,
            data=SimpleNamespace(tool_name="   "),
        ),
        SimpleNamespace(
            type="tool.execution_start",
            data=SimpleNamespace(tool_name=42),
        ),
        SimpleNamespace(
            type="tool.execution_start",
            data=None,
        ),
    ],
)
def test_copilot_empty_execute_rejects_malformed_tool_call_events(
    monkeypatch: pytest.MonkeyPatch,
    bad_tool_event: Any,
) -> None:
    """Malformed `tool.execution_start` events raise sanitized `ProviderError` (`A-04`, `A-05`)."""

    class BadToolSession:
        def __init__(self) -> None:
            self._handlers: list[Callable[[Any], None]] = []

        def on(self, handler: Callable[[Any], None]) -> Callable[[], None]:
            self._handlers.append(handler)
            return lambda: None

        async def send_and_wait(self, _prompt: str, *, timeout: float = 60.0) -> Any:
            _ = timeout
            for handler in list(self._handlers):
                handler(bad_tool_event)
            return SimpleNamespace(data=SimpleNamespace(content="READY", output_tokens=None))

        async def disconnect(self) -> None:
            return None

    class FakeCopilotClient:
        def __init__(self, **_kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> FakeCopilotClient:
            return self

        async def __aexit__(self, *_args: object) -> None:
            return None

        async def create_session(self, **_kwargs: Any) -> BadToolSession:
            return BadToolSession()

    monkeypatch.setattr(copilot_mod, "CopilotClient", FakeCopilotClient)

    provider = CopilotEmptyProvider(_make_config(model=SYNTHETIC_DEPLOYMENT_MARKER))
    with pytest.raises(ProviderError) as exc_info:
        provider.execute(_make_request())

    err_text = str(exc_info.value)
    assert SYNTHETIC_URL_MARKER not in err_text
    assert SYNTHETIC_DEPLOYMENT_MARKER not in err_text
    assert exc_info.value.__cause__ is None
    assert exc_info.value.__context__ is None
