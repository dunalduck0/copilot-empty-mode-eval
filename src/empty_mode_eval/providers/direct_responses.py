"""1-round Direct Azure OpenAI Responses API adapter (`C-03`, `A-02`..`A-05`)."""

from __future__ import annotations

import time
from collections.abc import Mapping, Sequence
from typing import Any, Final, cast

from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from openai import OpenAI

from empty_mode_eval.config import RuntimeConfig
from empty_mode_eval.contracts import (
    ExecutionRequest,
    ExecutionResult,
    ProviderError,
    TokenUsage,
)

AZURE_AI_SCOPE: Final[str] = "https://ai.azure.com/.default"
PROVIDER_NAME: Final[str] = "direct_responses"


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


def _extract_response_text(response: object) -> str:
    if not _is_record(response):
        raise _BoundaryParseError(
            "Direct Azure Responses API returned an empty or missing response payload."
        )

    if _has_field(response, "output_text"):
        raw_output_text = _read_field(response, "output_text")
        if raw_output_text is not None:
            if not isinstance(raw_output_text, str):
                raise _BoundaryParseError(
                    "Direct Azure Responses API returned a non-string output_text field."
                )
            if raw_output_text.strip():
                return raw_output_text

    raw_output = _read_field(response, "output")
    if isinstance(raw_output, Sequence) and not isinstance(raw_output, (str, bytes)):
        output_seq = cast(Sequence[object], raw_output)
        fragments: list[str] = []
        for item in output_seq:
            if not _is_record(item):
                raise _BoundaryParseError(
                    "Direct Azure Responses API returned a malformed output item."
                )
            item_type = _read_field(item, "type")
            if item_type not in (None, "message"):
                continue
            content_items = _read_field(item, "content")
            if content_items is None:
                continue
            if not isinstance(content_items, Sequence) or isinstance(content_items, (str, bytes)):
                raise _BoundaryParseError(
                    "Direct Azure Responses API returned malformed message content."
                )
            content_seq = cast(Sequence[object], content_items)
            for block in content_seq:
                if not _is_record(block):
                    raise _BoundaryParseError(
                        "Direct Azure Responses API returned a malformed content block."
                    )
                block_type = _read_field(block, "type")
                if block_type not in (None, "output_text"):
                    continue
                block_text = _read_field(block, "text")
                if not isinstance(block_text, str):
                    raise _BoundaryParseError(
                        "Direct Azure Responses API returned a non-string output_text block."
                    )
                fragments.append(block_text)

        joined = "".join(fragments)
        if joined.strip():
            return joined

    raise _BoundaryParseError(
        "Direct Azure Responses API returned an empty or missing response text."
    )


def _extract_finish_reason(response: object) -> str | None:
    incomplete_details = _read_field(response, "incomplete_details")
    if incomplete_details is not None:
        if not _is_record(incomplete_details):
            raise _BoundaryParseError(
                "Direct Azure Responses API returned malformed incomplete_details."
            )
        incomplete_reason = _read_field(incomplete_details, "reason")
        if incomplete_reason is not None:
            if not isinstance(incomplete_reason, str):
                raise _BoundaryParseError(
                    "Direct Azure Responses API returned a non-string incomplete reason."
                )
            if incomplete_reason.strip():
                return incomplete_reason.strip()

    for attr_name in ("finish_reason", "status"):
        raw_val = _read_field(response, attr_name)
        if raw_val is not None:
            if not isinstance(raw_val, str):
                raise _BoundaryParseError(
                    f"Direct Azure Responses API returned a non-string {attr_name}."
                )
            if raw_val.strip():
                return raw_val.strip()

    return None


def _extract_token_usage(response: object) -> TokenUsage:
    raw_usage = _read_field(response, "usage")
    if raw_usage is None:
        return TokenUsage()
    if not _is_record(raw_usage):
        raise _BoundaryParseError("Direct Azure Responses API returned a malformed usage payload.")

    input_tokens = _read_field(raw_usage, "input_tokens")
    output_tokens = _read_field(raw_usage, "output_tokens")

    input_details = _read_field(raw_usage, "input_tokens_details")
    if input_details is not None and not _is_record(input_details):
        raise _BoundaryParseError(
            "Direct Azure Responses API returned malformed input_tokens_details."
        )
    cached_tokens = _read_field(raw_usage, "cached_tokens")
    if cached_tokens is None and input_details is not None:
        cached_tokens = _read_field(input_details, "cached_tokens")

    output_details = _read_field(raw_usage, "output_tokens_details")
    if output_details is not None and not _is_record(output_details):
        raise _BoundaryParseError(
            "Direct Azure Responses API returned malformed output_tokens_details."
        )
    reasoning_tokens = _read_field(raw_usage, "reasoning_tokens")
    if reasoning_tokens is None and output_details is not None:
        reasoning_tokens = _read_field(output_details, "reasoning_tokens")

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
            "Direct Azure Responses API returned invalid consumed token counts."
        )

    return usage


class DirectResponsesProvider:
    """1-round adapter for Direct Azure OpenAI Responses API (`C-03`)."""

    def __init__(self, config: RuntimeConfig) -> None:
        self._config = config

    def execute(self, request: ExecutionRequest) -> ExecutionResult:
        """Execute a single round against the Azure deployment via `responses.create`."""
        start_time = time.perf_counter()
        raw_response: Any = None
        failure_message: str | None = None

        try:
            credential = DefaultAzureCredential()
            token_provider = get_bearer_token_provider(credential, AZURE_AI_SCOPE)
            client: Any = OpenAI(
                base_url=self._config.azure_base_url,
                api_key=token_provider,
                timeout=self._config.timeout_seconds,
            )
            # Direct Azure Responses uses the deployment's fixed context window;
            # never send context-length overrides or conflate them with max_output_tokens.
            raw_response = client.responses.create(
                model=self._config.azure_deployment,
                input=request.prompt,
                instructions=request.system_prompt,
                reasoning={"effort": request.reasoning_effort},
            )
        except Exception:
            failure_message = (
                "Direct Azure Responses API request failed due to a transport, "
                "authentication, or provider error."
            )

        if failure_message is not None:
            raise ProviderError(failure_message)

        elapsed_ms = max(0.0, (time.perf_counter() - start_time) * 1000.0)
        parsed_result: ExecutionResult | None = None
        parse_error_message: str | None = None

        try:
            response_text = _extract_response_text(raw_response)
            finish_reason = _extract_finish_reason(raw_response)
            usage = _extract_token_usage(raw_response)
            parsed_result = ExecutionResult(
                provider_name=PROVIDER_NAME,
                model=self._config.azure_deployment,
                response_text=response_text,
                finish_reason=finish_reason,
                usage=usage,
                elapsed_ms=elapsed_ms,
                tool_calls=(),
            )
        except _BoundaryParseError as exc:
            parse_error_message = str(exc)
        except Exception:
            parse_error_message = "Direct Azure Responses API response failed boundary validation."

        if parse_error_message is not None or parsed_result is None:
            raise ProviderError(
                parse_error_message
                or "Direct Azure Responses API response failed boundary validation."
            )

        return parsed_result


__all__ = [
    "AZURE_AI_SCOPE",
    "PROVIDER_NAME",
    "DirectResponsesProvider",
]
