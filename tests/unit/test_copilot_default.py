"""Unit tests for `empty_mode_eval.providers.copilot_default` (`C-05`, `A-03`..`A-05`)."""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from copilot import PermissionHandler
from copilot.session_events import (
    AssistantMessageData,
    AssistantUsageData,
    SessionErrorData,
    SessionEventType,
    ToolExecutionStartData,
    UserMessageData,
)

import empty_mode_eval.providers.copilot_default as copilot_default_mod
from empty_mode_eval.config import RuntimeConfig
from empty_mode_eval.contracts import (
    ContextTier,
    ExecutionRequest,
    ExecutionResult,
    Provider,
    ProviderError,
    ReasoningEffort,
    TokenUsage,
)
from empty_mode_eval.providers.copilot_default import PROVIDER_NAME, CopilotDefaultProvider

SYNTHETIC_URL_MARKER = "https://secret-endpoint-marker.openai.azure.com/openai/v1/"
SYNTHETIC_DEPLOYMENT_MARKER = "secret-deployment-marker-gpt-5.6"
SYNTHETIC_TOKEN_MARKER = "ghu_secret_github_token_marker_1234567890"


def _make_config(
    *,
    model: str = "gpt-5.6-luna",
    reasoning_effort: ReasoningEffort = "high",
    context_tier: ContextTier = "long_context",
    timeout_seconds: float = 45.0,
) -> RuntimeConfig:
    return RuntimeConfig(
        azure_base_url=SYNTHETIC_URL_MARKER,
        azure_deployment=model,
        copilot_model=model,
        reasoning_effort=reasoning_effort,
        context_tier=context_tier,
        timeout_seconds=timeout_seconds,
    )


def _make_request(
    *,
    prompt: str = "List the files in the repository root and summarize them.",
    system_prompt: str | None = None,
    reasoning_effort: ReasoningEffort = "high",
    context_tier: ContextTier = "long_context",
) -> ExecutionRequest:
    return ExecutionRequest(
        prompt=prompt,
        system_prompt=system_prompt,
        reasoning_effort=reasoning_effort,
        context_tier=context_tier,
    )


def test_copilot_default_provider_conforms_to_provider_protocol() -> None:
    """`CopilotDefaultProvider` satisfies the `Provider` runtime protocol (`C-01`, `C-05`)."""
    provider = CopilotDefaultProvider(_make_config())
    assert isinstance(provider, Provider)
    assert PROVIDER_NAME == "copilot_default"


def test_copilot_default_execute_uses_builtin_endpoint_default_mode_and_records_tool_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`execute()` uses default agentic mode, built-in CAPI, default tools, and records tools."""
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
            events = [
                SimpleNamespace(
                    type=SessionEventType.ASSISTANT_USAGE,
                    data=AssistantUsageData(
                        model="gpt-5.6-luna",
                        input_tokens=1500,
                        output_tokens=45,
                        cache_read_tokens=200,
                        reasoning_tokens=15,
                        finish_reason="tool_calls",
                    ),
                ),
                SimpleNamespace(
                    type=SessionEventType.TOOL_EXECUTION_START,
                    data=ToolExecutionStartData(tool_call_id="call-1", tool_name="glob"),
                ),
                SimpleNamespace(
                    type=SessionEventType.TOOL_EXECUTION_START,
                    data=ToolExecutionStartData(tool_call_id="call-2", tool_name="view"),
                ),
                SimpleNamespace(
                    type=SessionEventType.ASSISTANT_USAGE,
                    data=AssistantUsageData(
                        model="gpt-5.6-luna",
                        input_tokens=1900,
                        output_tokens=80,
                        cache_read_tokens=1200,
                        reasoning_tokens=25,
                        finish_reason="stop",
                    ),
                ),
                SimpleNamespace(
                    type=SessionEventType.ASSISTANT_MESSAGE,
                    data=AssistantMessageData(
                        content="Found AGENTS.md and pyproject.toml.",
                        message_id="msg-final",
                        output_tokens=80,
                    ),
                ),
            ]
            for event in events:
                for handler in list(self._handlers):
                    handler(event)
            return events[-1]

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

    monkeypatch.setattr(copilot_default_mod, "CopilotClient", FakeCopilotClient)

    config = _make_config(
        model="gpt-5.6-luna",
        reasoning_effort="high",
        context_tier="long_context",
        timeout_seconds=45.0,
    )
    request = _make_request(
        prompt="Inspect root files.",
        system_prompt=None,
        reasoning_effort="high",
        context_tier="long_context",
    )

    provider = CopilotDefaultProvider(config)
    result = provider.execute(request)

    client_kwargs = recorded["client_kwargs"]
    assert client_kwargs.get("mode") != "empty"
    assert client_kwargs["mode"] == "coding-agent"
    assert client_kwargs["github"] == {"use_logged_in_user": True}
    assert "models" not in client_kwargs

    session_kwargs = recorded["session_kwargs"]
    assert session_kwargs["model"] == "gpt-5.6-luna"
    assert session_kwargs["github"] == {"capi": {"enabled": True}}
    assert "system_message" not in session_kwargs
    assert "tools" not in session_kwargs
    assert session_kwargs["permissions"] == {
        "on_request": cast(Any, PermissionHandler).approve_all,
    }

    inference_opt = session_kwargs["inference"]
    assert inference_opt["reasoning_effort"] == "high"
    assert inference_opt["context_tier"] == "long_context"
    assert "providers" not in inference_opt
    assert "default_provider" not in inference_opt
    assert "models" not in inference_opt

    assert recorded["send_prompt"] == "Inspect root files."
    assert recorded["send_timeout"] == 45.0
    assert recorded.get("session_disconnected") is True
    assert recorded.get("client_stopped") is True

    assert isinstance(result, ExecutionResult)
    assert result.provider_name == "copilot_default"
    assert result.model == "gpt-5.6-luna"
    assert result.response_text == "Found AGENTS.md and pyproject.toml."
    assert result.finish_reason == "stop"
    assert result.elapsed_ms >= 0.0
    assert result.tool_calls == ("glob", "view")
    assert result.usage == TokenUsage(
        input_tokens=3400,
        output_tokens=125,
        cached_tokens=1400,
        reasoning_tokens=40,
    )


def test_copilot_default_execute_appends_system_prompt_and_preserves_none_usage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`system_prompt` uses `mode='append'` (never `'replace'`) and preserves `None` usage."""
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

    monkeypatch.setattr(copilot_default_mod, "CopilotClient", FakeCopilotClient)

    provider = CopilotDefaultProvider(_make_config())
    result = provider.execute(_make_request(system_prompt="Be concise and read-only."))

    assert recorded["session_kwargs"]["system_message"] == {
        "mode": "append",
        "content": "Be concise and read-only.",
    }
    assert recorded["session_kwargs"]["system_message"]["mode"] != "replace"
    assert "tools" not in recorded["session_kwargs"]
    assert result.response_text == "pong"
    assert result.finish_reason is None
    assert result.tool_calls == ()
    assert result.usage == TokenUsage(
        input_tokens=None,
        output_tokens=None,
        cached_tokens=None,
        reasoning_tokens=None,
    )


def test_copilot_default_execute_preserves_duplicate_tool_order_and_untyped_tool_events(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ordered built-in tool calls (including repeats and untyped events) and `None` fields work."""

    class UntypedToolSession:
        def __init__(self) -> None:
            self._handlers: list[Callable[[Any], None]] = []

        def on(self, handler: Callable[[Any], None]) -> Callable[[], None]:
            self._handlers.append(handler)
            return lambda: None

        async def send_and_wait(self, _prompt: str, *, timeout: float = 60.0) -> Any:
            _ = timeout
            events = [
                SimpleNamespace(
                    type="tool.execution_start",
                    data=SimpleNamespace(tool_name="glob"),
                ),
                SimpleNamespace(
                    data=ToolExecutionStartData(tool_call_id="call-2", tool_name="view"),
                ),
                SimpleNamespace(
                    type=SessionEventType.TOOL_EXECUTION_START,
                    data=SimpleNamespace(tool_name="view"),
                ),
                SimpleNamespace(
                    data=AssistantUsageData(
                        model="gpt-5.6-luna",
                        input_tokens=500,
                        output_tokens=20,
                        cache_read_tokens=None,
                        reasoning_tokens=None,
                        finish_reason="stop",
                    )
                ),
                SimpleNamespace(
                    data=AssistantMessageData(
                        content="Read two files.",
                        message_id="msg-1",
                        output_tokens=20,
                    )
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

        async def create_session(self, **_kwargs: Any) -> UntypedToolSession:
            return UntypedToolSession()

    monkeypatch.setattr(copilot_default_mod, "CopilotClient", FakeCopilotClient)

    provider = CopilotDefaultProvider(_make_config())
    result = provider.execute(_make_request())

    assert result.tool_calls == ("glob", "view", "view")
    assert result.usage == TokenUsage(
        input_tokens=500,
        output_tokens=20,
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
def test_copilot_default_execute_rejects_missing_or_empty_assistant_response(
    monkeypatch: pytest.MonkeyPatch,
    bad_reply: Any,
) -> None:
    """Missing, blank, or non-string assistant message raises sanitized `ProviderError` (`C-05`)."""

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

    monkeypatch.setattr(copilot_default_mod, "CopilotClient", FakeCopilotClient)

    config = _make_config(model=SYNTHETIC_DEPLOYMENT_MARKER)
    provider = CopilotDefaultProvider(config)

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
def test_copilot_default_execute_rejects_malformed_usage_telemetry(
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

    monkeypatch.setattr(copilot_default_mod, "CopilotClient", FakeCopilotClient)

    config = _make_config(model=SYNTHETIC_DEPLOYMENT_MARKER)
    provider = CopilotDefaultProvider(config)

    with pytest.raises(ProviderError) as exc_info:
        provider.execute(_make_request())

    err_text = str(exc_info.value)
    assert SYNTHETIC_URL_MARKER not in err_text
    assert SYNTHETIC_DEPLOYMENT_MARKER not in err_text
    assert exc_info.value.__cause__ is None
    assert exc_info.value.__context__ is None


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
            data=SimpleNamespace(tool_name=123),
        ),
        SimpleNamespace(
            type="tool.execution_start",
            data=None,
        ),
    ],
)
def test_copilot_default_execute_rejects_malformed_tool_call_events(
    monkeypatch: pytest.MonkeyPatch,
    bad_tool_event: Any,
) -> None:
    """Malformed, blank, or non-string tool-call events raise sanitized `ProviderError` (`A-04`)."""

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

    monkeypatch.setattr(copilot_default_mod, "CopilotClient", FakeCopilotClient)

    config = _make_config(model=SYNTHETIC_DEPLOYMENT_MARKER)
    provider = CopilotDefaultProvider(config)

    with pytest.raises(ProviderError) as exc_info:
        provider.execute(_make_request())

    err_text = str(exc_info.value)
    assert SYNTHETIC_URL_MARKER not in err_text
    assert SYNTHETIC_DEPLOYMENT_MARKER not in err_text
    assert exc_info.value.__cause__ is None
    assert exc_info.value.__context__ is None


@pytest.mark.parametrize("failure_stage", ["client_init", "create_session", "send_and_wait"])
def test_copilot_default_execute_sanitizes_sdk_and_auth_exceptions_without_fallback(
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

    monkeypatch.setattr(copilot_default_mod, "CopilotClient", FakeCopilotClient)

    config = _make_config(model=SYNTHETIC_DEPLOYMENT_MARKER)
    provider = CopilotDefaultProvider(config)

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
def test_copilot_default_execute_ignores_user_message_events_when_assistant_reply_is_missing(
    monkeypatch: pytest.MonkeyPatch,
    user_event: Any,
) -> None:
    """Preceding `user.message` events are never returned as assistant answers (`C-05`)."""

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

    monkeypatch.setattr(copilot_default_mod, "CopilotClient", FakeCopilotClient)

    provider = CopilotDefaultProvider(_make_config())
    with pytest.raises(ProviderError) as exc_info:
        provider.execute(_make_request())
    assert "User prompt" not in str(exc_info.value)
    assert "Untyped user prompt" not in str(exc_info.value)


def test_copilot_default_execute_rejects_session_error_even_when_assistant_message_was_emitted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Recorded `session.error` raises `ProviderError` even if assistant text arrived (`C-05`)."""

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

    monkeypatch.setattr(copilot_default_mod, "CopilotClient", FakeCopilotClient)

    provider = CopilotDefaultProvider(_make_config(model=SYNTHETIC_DEPLOYMENT_MARKER))
    with pytest.raises(ProviderError) as exc_info:
        provider.execute(_make_request())

    err_text = str(exc_info.value)
    assert "session error" in err_text.lower()
    assert SYNTHETIC_TOKEN_MARKER not in err_text
    assert SYNTHETIC_DEPLOYMENT_MARKER not in err_text
    assert exc_info.value.__cause__ is None
    assert exc_info.value.__context__ is None


def test_copilot_default_execute_rejects_malformed_usage_in_later_multistep_event(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Any malformed `assistant.usage` event in a multi-step turn raises `ProviderError`."""

    class MultiStepBadUsageSession:
        def __init__(self) -> None:
            self._handlers: list[Callable[[Any], None]] = []

        def on(self, handler: Callable[[Any], None]) -> Callable[[], None]:
            self._handlers.append(handler)
            return lambda: None

        async def send_and_wait(self, _prompt: str, *, timeout: float = 60.0) -> Any:
            _ = timeout
            events = [
                SimpleNamespace(
                    type=SessionEventType.ASSISTANT_USAGE,
                    data=AssistantUsageData(
                        model="gpt-5.6-luna",
                        input_tokens=100,
                        output_tokens=20,
                        cache_read_tokens=10,
                        reasoning_tokens=None,
                        finish_reason="tool_calls",
                    ),
                ),
                SimpleNamespace(
                    type=SessionEventType.TOOL_EXECUTION_START,
                    data=ToolExecutionStartData(tool_call_id="call-1", tool_name="glob"),
                ),
                SimpleNamespace(
                    type=SessionEventType.ASSISTANT_USAGE,
                    data=SimpleNamespace(
                        input_tokens=200,
                        output_tokens=-5,
                        cache_read_tokens=0,
                        reasoning_tokens=None,
                        finish_reason="stop",
                    ),
                ),
                SimpleNamespace(
                    type=SessionEventType.ASSISTANT_MESSAGE,
                    data=AssistantMessageData(content="Done.", message_id="msg-2"),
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

        async def create_session(self, **_kwargs: Any) -> MultiStepBadUsageSession:
            return MultiStepBadUsageSession()

    monkeypatch.setattr(copilot_default_mod, "CopilotClient", FakeCopilotClient)

    provider = CopilotDefaultProvider(_make_config(model=SYNTHETIC_DEPLOYMENT_MARKER))
    with pytest.raises(ProviderError) as exc_info:
        provider.execute(_make_request())

    err_text = str(exc_info.value)
    assert SYNTHETIC_URL_MARKER not in err_text
    assert SYNTHETIC_DEPLOYMENT_MARKER not in err_text
    assert exc_info.value.__cause__ is None
    assert exc_info.value.__context__ is None


@pytest.mark.parametrize("should_fail", [False, True])
def test_copilot_default_execute_uses_isolated_temp_base_directory_and_preserves_workspace_cwd(
    monkeypatch: pytest.MonkeyPatch,
    should_fail: bool,
) -> None:
    """Isolated temp `base_directory` outlives shutdown, cleans up on success/error, keeps cwd."""
    initial_cwd = os.getcwd()
    observed: dict[str, Any] = {}

    class TrackingSession:
        def on(self, _handler: Callable[[Any], None]) -> Callable[[], None]:
            return lambda: None

        async def send_and_wait(self, _prompt: str, *, timeout: float = 60.0) -> Any:
            _ = timeout
            observed["cwd_during_turn"] = os.getcwd()
            observed["base_dir_exists_during_turn"] = Path(observed["base_directory"]).is_dir()
            if should_fail:
                raise RuntimeError("boom during turn")
            return SimpleNamespace(data=AssistantMessageData(content="OK", message_id="msg-1"))

        async def disconnect(self) -> None:
            observed["base_dir_exists_at_disconnect"] = Path(observed["base_directory"]).is_dir()

    class TrackingCopilotClient:
        def __init__(self, **kwargs: Any) -> None:
            runtime = kwargs.get("runtime")
            observed["runtime"] = runtime
            observed["base_directory"] = getattr(runtime, "base_directory", None)
            observed["runtime_working_directory"] = getattr(runtime, "working_directory", None)

        async def __aenter__(self) -> TrackingCopilotClient:
            return self

        async def __aexit__(self, *_args: object) -> None:
            observed["base_dir_exists_at_stop"] = Path(observed["base_directory"]).is_dir()

        async def create_session(self, **kwargs: Any) -> TrackingSession:
            observed["session_kwargs"] = kwargs
            return TrackingSession()

    monkeypatch.setattr(copilot_default_mod, "CopilotClient", TrackingCopilotClient)

    provider = CopilotDefaultProvider(_make_config())
    if should_fail:
        with pytest.raises(ProviderError):
            provider.execute(_make_request())
    else:
        result = provider.execute(_make_request())
        assert result.response_text == "OK"

    base_dir = observed["base_directory"]
    assert isinstance(base_dir, str)
    assert base_dir != initial_cwd
    assert observed["runtime_working_directory"] is None
    assert "working_directory" not in observed["session_kwargs"]
    assert observed["cwd_during_turn"] == initial_cwd
    assert os.getcwd() == initial_cwd
    assert observed["base_dir_exists_during_turn"] is True
    assert observed["base_dir_exists_at_disconnect"] is True
    assert observed["base_dir_exists_at_stop"] is True
    assert not Path(base_dir).exists()


@pytest.mark.parametrize(
    ("reply_finish_reason", "expected_finish_reason"),
    [
        ("stop", "stop"),
        (None, None),
    ],
)
def test_copilot_default_execute_tracks_final_step_finish_reason_over_earlier_tool_calls(
    monkeypatch: pytest.MonkeyPatch,
    reply_finish_reason: str | None,
    expected_finish_reason: str | None,
) -> None:
    """Usage reasons `['tool_calls', None]` do not retain `'tool_calls'` or block reply fallback."""

    class FinalStepFinishSession:
        def __init__(self) -> None:
            self._handlers: list[Callable[[Any], None]] = []

        def on(self, handler: Callable[[Any], None]) -> Callable[[], None]:
            self._handlers.append(handler)
            return lambda: None

        async def send_and_wait(self, _prompt: str, *, timeout: float = 60.0) -> Any:
            _ = timeout
            reply_data = (
                SimpleNamespace(content="Done.", finish_reason=reply_finish_reason)
                if reply_finish_reason is not None
                else SimpleNamespace(content="Done.")
            )
            events = [
                SimpleNamespace(
                    type=SessionEventType.ASSISTANT_USAGE,
                    data=AssistantUsageData(
                        model="gpt-5.6-luna",
                        input_tokens=100,
                        output_tokens=20,
                        cache_read_tokens=10,
                        reasoning_tokens=5,
                        finish_reason="tool_calls",
                    ),
                ),
                SimpleNamespace(
                    type=SessionEventType.TOOL_EXECUTION_START,
                    data=ToolExecutionStartData(tool_call_id="call-1", tool_name="view"),
                ),
                SimpleNamespace(
                    type=SessionEventType.ASSISTANT_USAGE,
                    data=AssistantUsageData(
                        model="gpt-5.6-luna",
                        input_tokens=150,
                        output_tokens=30,
                        cache_read_tokens=40,
                        reasoning_tokens=7,
                        finish_reason=None,
                    ),
                ),
                SimpleNamespace(
                    type=SessionEventType.ASSISTANT_MESSAGE,
                    data=reply_data,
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

        async def create_session(self, **_kwargs: Any) -> FinalStepFinishSession:
            return FinalStepFinishSession()

    monkeypatch.setattr(copilot_default_mod, "CopilotClient", FakeCopilotClient)

    provider = CopilotDefaultProvider(_make_config())
    result = provider.execute(_make_request())

    assert result.finish_reason == expected_finish_reason
    assert result.tool_calls == ("view",)
    assert result.usage == TokenUsage(
        input_tokens=250,
        output_tokens=50,
        cached_tokens=50,
        reasoning_tokens=12,
    )


@pytest.mark.parametrize("usage_event_type", [SessionEventType.ASSISTANT_USAGE, "assistant.usage"])
def test_copilot_default_execute_parses_explicit_assistant_usage_with_only_output_tokens(
    monkeypatch: pytest.MonkeyPatch,
    usage_event_type: Any,
) -> None:
    """Explicit `assistant.usage` events with only `output_tokens` are parsed, not dropped."""

    class OutputOnlyUsageSession:
        def __init__(self) -> None:
            self._handlers: list[Callable[[Any], None]] = []

        def on(self, handler: Callable[[Any], None]) -> Callable[[], None]:
            self._handlers.append(handler)
            return lambda: None

        async def send_and_wait(self, _prompt: str, *, timeout: float = 60.0) -> Any:
            _ = timeout
            usage_event = SimpleNamespace(
                type=usage_event_type,
                data=SimpleNamespace(output_tokens=12),
            )
            reply_event = SimpleNamespace(
                type=SessionEventType.ASSISTANT_MESSAGE,
                data=AssistantMessageData(content="Done.", message_id="msg-1", output_tokens=None),
            )
            for event in (usage_event, reply_event):
                for handler in list(self._handlers):
                    handler(event)
            return reply_event

        async def disconnect(self) -> None:
            return None

    class FakeCopilotClient:
        def __init__(self, **_kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> FakeCopilotClient:
            return self

        async def __aexit__(self, *_args: object) -> None:
            return None

        async def create_session(self, **_kwargs: Any) -> OutputOnlyUsageSession:
            return OutputOnlyUsageSession()

    monkeypatch.setattr(copilot_default_mod, "CopilotClient", FakeCopilotClient)

    provider = CopilotDefaultProvider(_make_config())
    result = provider.execute(_make_request())

    assert result.usage == TokenUsage(
        input_tokens=None,
        output_tokens=12,
        cached_tokens=None,
        reasoning_tokens=None,
    )


@pytest.mark.parametrize("usage_event_type", [SessionEventType.ASSISTANT_USAGE, "assistant.usage"])
def test_copilot_default_execute_rejects_explicit_assistant_usage_with_negative_output_tokens(
    monkeypatch: pytest.MonkeyPatch,
    usage_event_type: Any,
) -> None:
    """Explicit `assistant.usage` events with only `output_tokens=-5` fail boundary validation."""

    class NegativeOutputOnlyUsageSession:
        def __init__(self) -> None:
            self._handlers: list[Callable[[Any], None]] = []

        def on(self, handler: Callable[[Any], None]) -> Callable[[], None]:
            self._handlers.append(handler)
            return lambda: None

        async def send_and_wait(self, _prompt: str, *, timeout: float = 60.0) -> Any:
            _ = timeout
            usage_event = SimpleNamespace(
                type=usage_event_type,
                data=SimpleNamespace(output_tokens=-5),
            )
            reply_event = SimpleNamespace(
                type=SessionEventType.ASSISTANT_MESSAGE,
                data=AssistantMessageData(content="Done.", message_id="msg-1", output_tokens=None),
            )
            for event in (usage_event, reply_event):
                for handler in list(self._handlers):
                    handler(event)
            return reply_event

        async def disconnect(self) -> None:
            return None

    class FakeCopilotClient:
        def __init__(self, **_kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> FakeCopilotClient:
            return self

        async def __aexit__(self, *_args: object) -> None:
            return None

        async def create_session(self, **_kwargs: Any) -> NegativeOutputOnlyUsageSession:
            return NegativeOutputOnlyUsageSession()

    monkeypatch.setattr(copilot_default_mod, "CopilotClient", FakeCopilotClient)

    provider = CopilotDefaultProvider(_make_config(model=SYNTHETIC_DEPLOYMENT_MARKER))
    with pytest.raises(ProviderError) as exc_info:
        provider.execute(_make_request())

    err_text = str(exc_info.value)
    assert SYNTHETIC_URL_MARKER not in err_text
    assert SYNTHETIC_DEPLOYMENT_MARKER not in err_text
    assert exc_info.value.__cause__ is None
    assert exc_info.value.__context__ is None
