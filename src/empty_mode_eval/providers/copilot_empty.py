"""1-round Microsoft Copilot SDK `mode='empty'` built-in endpoint adapter (`C-04`)."""

from __future__ import annotations

import asyncio
import inspect
import tempfile
import time
from collections.abc import Mapping, Sequence
from typing import Any, Final, cast

from copilot import CopilotClient, RuntimeConnection, SystemMessageConfig, ToolSet
from copilot.session_events import (
    AssistantMessageData,
    AssistantUsageData,
    SessionErrorData,
    SessionEventType,
    ToolExecutionStartData,
)

from empty_mode_eval.config import RuntimeConfig
from empty_mode_eval.contracts import (
    ExecutionRequest,
    ExecutionResult,
    ProviderError,
    TokenUsage,
)

PROVIDER_NAME: Final[str] = "copilot_empty"

_USAGE_FIELD_NAMES: Final[tuple[str, ...]] = (
    "input_tokens",
    "cache_read_tokens",
    "cached_tokens",
    "reasoning_tokens",
    "finish_reason",
)


class _BoundaryParseError(Exception):
    """Internal marker for sanitized boundary-parsing failures."""


def _is_record(value: object) -> bool:
    return not (
        value is None
        or isinstance(value, (bool, int, float, str, bytes, list, tuple, set, frozenset))
    )


def _has_field(source: object, name: str) -> bool:
    if isinstance(source, Mapping):
        return name in source
    return hasattr(source, name)


def _read_field(source: object, name: str) -> object:
    if isinstance(source, Mapping):
        mapping_source = cast(Mapping[str, object], source)
        return mapping_source.get(name)
    return getattr(source, name, None)


async def _maybe_await(value: Any) -> Any:
    if inspect.isawaitable(value):
        return await value
    return value


def _unwrap_event_data(event: object) -> object:
    if _is_record(event) and _has_field(event, "data"):
        return _read_field(event, "data")
    return event


def _is_tool_execution_start_event(event: object, data: object) -> bool:
    if isinstance(data, ToolExecutionStartData):
        return True
    if not _is_record(event):
        return False
    event_type = _read_field(event, "type")
    return event_type in (SessionEventType.TOOL_EXECUTION_START, "tool.execution_start")


def _extract_tool_calls(tool_start_payloads: Sequence[object]) -> tuple[str, ...]:
    observed: list[str] = []
    for payload in tool_start_payloads:
        if not _is_record(payload):
            raise _BoundaryParseError(
                "Copilot SDK empty-mode session returned a malformed tool-call event."
            )
        tool_name = _read_field(payload, "tool_name")
        if not isinstance(tool_name, str) or not tool_name.strip():
            raise _BoundaryParseError(
                "Copilot SDK empty-mode session returned a blank or non-string tool name."
            )
        observed.append(tool_name.strip())
    return tuple(observed)


def _looks_like_usage_payload(data: object) -> bool:
    if isinstance(data, AssistantUsageData):
        return True
    if not _is_record(data):
        return False
    if _has_field(data, "content") and not any(
        _has_field(data, field_name) for field_name in _USAGE_FIELD_NAMES
    ):
        return False
    return any(_has_field(data, field_name) for field_name in _USAGE_FIELD_NAMES)


def _is_assistant_message_event(event: object, data: object) -> bool:
    if isinstance(data, AssistantMessageData):
        return True
    if not _is_record(event) or not _is_record(data):
        return False
    event_type = _read_field(event, "type")
    if event_type not in (SessionEventType.ASSISTANT_MESSAGE, "assistant.message"):
        return False
    return _has_field(data, "content")


def _extract_response_text(
    reply_event: object,
    message_payloads: Sequence[object],
) -> str:
    candidates: list[object] = []
    if reply_event is not None:
        candidates.append(_unwrap_event_data(reply_event))
        candidates.append(reply_event)
    candidates.extend(reversed(message_payloads))

    for candidate in candidates:
        if not _is_record(candidate):
            continue
        for field_name in ("content", "response_text"):
            if not _has_field(candidate, field_name):
                continue
            raw_text = _read_field(candidate, field_name)
            if raw_text is None:
                continue
            if not isinstance(raw_text, str):
                raise _BoundaryParseError(
                    "Copilot SDK empty-mode session returned a non-string assistant response."
                )
            if raw_text.strip():
                return raw_text

    raise _BoundaryParseError(
        "Copilot SDK empty-mode session returned an empty or missing assistant response."
    )


def _extract_usage_and_finish_reason(
    reply_event: object,
    usage_payloads: Sequence[object],
    message_payloads: Sequence[object],
) -> tuple[TokenUsage, str | None]:
    usage_source: object = None
    if usage_payloads:
        usage_source = usage_payloads[-1]
    elif reply_event is not None and _is_record(reply_event):
        unwrapped = _unwrap_event_data(reply_event)
        if _is_record(unwrapped) and _has_field(unwrapped, "usage"):
            usage_source = _read_field(unwrapped, "usage")
        elif _has_field(reply_event, "usage"):
            usage_source = _read_field(reply_event, "usage")

    input_tokens: object = None
    output_tokens: object = None
    cached_tokens: object = None
    reasoning_tokens: object = None
    finish_reason: str | None = None

    if usage_source is not None:
        if not _is_record(usage_source):
            raise _BoundaryParseError(
                "Copilot SDK empty-mode session returned a malformed usage payload."
            )
        input_tokens = _read_field(usage_source, "input_tokens")
        output_tokens = _read_field(usage_source, "output_tokens")
        if _has_field(usage_source, "cached_tokens"):
            cached_tokens = _read_field(usage_source, "cached_tokens")
        if cached_tokens is None and _has_field(usage_source, "cache_read_tokens"):
            cached_tokens = _read_field(usage_source, "cache_read_tokens")
        reasoning_tokens = _read_field(usage_source, "reasoning_tokens")

        raw_finish = _read_field(usage_source, "finish_reason")
        if raw_finish is not None:
            if not isinstance(raw_finish, str):
                raise _BoundaryParseError(
                    "Copilot SDK empty-mode session returned a non-string finish_reason."
                )
            if raw_finish.strip():
                finish_reason = raw_finish.strip()

    message_sources: list[object] = []
    if reply_event is not None:
        message_sources.append(_unwrap_event_data(reply_event))
    message_sources.extend(reversed(message_payloads))

    for msg_source in message_sources:
        if not _is_record(msg_source):
            continue
        if output_tokens is None and _has_field(msg_source, "output_tokens"):
            output_tokens = _read_field(msg_source, "output_tokens")
        if finish_reason is None and _has_field(msg_source, "finish_reason"):
            raw_msg_finish = _read_field(msg_source, "finish_reason")
            if raw_msg_finish is not None:
                if not isinstance(raw_msg_finish, str):
                    raise _BoundaryParseError(
                        "Copilot SDK empty-mode session returned a non-string finish_reason."
                    )
                if raw_msg_finish.strip():
                    finish_reason = raw_msg_finish.strip()

    usage: TokenUsage | None = None
    try:
        usage = TokenUsage(
            input_tokens=cast("int | None", input_tokens),
            output_tokens=cast("int | None", output_tokens),
            cached_tokens=cast("int | None", cached_tokens),
            reasoning_tokens=cast("int | None", reasoning_tokens),
        )
    except ValueError:
        usage = None

    if usage is None:
        raise _BoundaryParseError(
            "Copilot SDK empty-mode session returned invalid consumed token counts."
        )

    return usage, finish_reason


class CopilotEmptyProvider:
    """1-round adapter for Microsoft Copilot SDK `mode='empty'` built-in endpoint (`C-04`)."""

    def __init__(self, config: RuntimeConfig) -> None:
        self._config = config

    async def _run_turn(
        self,
        request: ExecutionRequest,
    ) -> tuple[object, list[object], list[object], list[object], bool]:
        usage_payloads: list[object] = []
        message_payloads: list[object] = []
        tool_start_payloads: list[object] = []
        session_error_seen = False

        def on_event(event: Any) -> None:
            nonlocal session_error_seen
            data = _unwrap_event_data(event)
            if isinstance(data, SessionErrorData) or (
                _is_record(event)
                and _read_field(event, "type") in (SessionEventType.SESSION_ERROR, "session.error")
            ):
                session_error_seen = True
                return
            if _is_tool_execution_start_event(event, data):
                tool_start_payloads.append(data)
                return
            if _looks_like_usage_payload(data):
                usage_payloads.append(data)
            elif _is_assistant_message_event(event, data):
                message_payloads.append(data)

        with tempfile.TemporaryDirectory(prefix="empty_mode_eval_") as base_dir:
            client: Any = CopilotClient(
                mode="empty",
                github={"use_logged_in_user": True},
                runtime=RuntimeConnection.for_default(base_directory=base_dir),
            )
            async with client:
                empty_tools = ToolSet()
                system_message: SystemMessageConfig = {
                    "mode": "replace",
                    "content": (request.system_prompt if request.system_prompt is not None else ""),
                }
                # Built-in CAPI endpoint only: never configure inference.providers (no BYOK).
                session: Any = await _maybe_await(
                    client.create_session(
                        model=self._config.copilot_model,
                        system_message=system_message,
                        github={"capi": {"enabled": True}},
                        tools={"available_tools": empty_tools, "definitions": []},
                        inference={
                            "reasoning_effort": request.reasoning_effort,
                            "context_tier": request.context_tier,
                        },
                    )
                )
                unsubscribe = (
                    session.on(on_event) if callable(getattr(session, "on", None)) else None
                )
                try:
                    reply_event = await _maybe_await(
                        session.send_and_wait(
                            request.prompt,
                            timeout=self._config.timeout_seconds,
                        )
                    )
                finally:
                    if callable(unsubscribe):
                        unsubscribe()
                    disconnect_fn = getattr(session, "disconnect", None)
                    if callable(disconnect_fn):
                        await _maybe_await(disconnect_fn())

        return (
            reply_event,
            usage_payloads,
            message_payloads,
            tool_start_payloads,
            session_error_seen,
        )

    def execute(self, request: ExecutionRequest) -> ExecutionResult:
        """Execute a single round on Copilot's built-in endpoint in `mode='empty'` (`C-04`)."""
        start_time = time.perf_counter()
        turn_output: tuple[object, list[object], list[object], list[object], bool] | None = None
        failure_message: str | None = None

        try:
            turn_output = asyncio.run(self._run_turn(request))
        except Exception:
            failure_message = (
                "Copilot SDK empty-mode execution failed due to an SDK, "
                "authentication, or session error."
            )

        if failure_message is not None or turn_output is None:
            raise ProviderError(
                failure_message or "Copilot SDK empty-mode execution failed due to an SDK error."
            )

        elapsed_ms = max(0.0, (time.perf_counter() - start_time) * 1000.0)
        (
            reply_event,
            usage_payloads,
            message_payloads,
            tool_start_payloads,
            session_error_seen,
        ) = turn_output
        if session_error_seen:
            raise ProviderError(
                "Copilot SDK empty-mode session reported a session error during execution."
            )

        parsed_result: ExecutionResult | None = None
        parse_error_message: str | None = None

        try:
            response_text = _extract_response_text(reply_event, message_payloads)
            tool_calls = _extract_tool_calls(tool_start_payloads)
            usage, finish_reason = _extract_usage_and_finish_reason(
                reply_event,
                usage_payloads,
                message_payloads,
            )
            parsed_result = ExecutionResult(
                provider_name=PROVIDER_NAME,
                model=self._config.copilot_model,
                response_text=response_text,
                finish_reason=finish_reason,
                usage=usage,
                elapsed_ms=elapsed_ms,
                tool_calls=tool_calls,
            )
        except _BoundaryParseError as exc:
            parse_error_message = str(exc)
        except Exception:
            parse_error_message = "Copilot SDK empty-mode response failed boundary validation."

        if parse_error_message is not None or parsed_result is None:
            raise ProviderError(
                parse_error_message or "Copilot SDK empty-mode response failed boundary validation."
            )

        return parsed_result


__all__ = [
    "PROVIDER_NAME",
    "CopilotEmptyProvider",
]
