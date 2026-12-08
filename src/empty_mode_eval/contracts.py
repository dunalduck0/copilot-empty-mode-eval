from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal, Protocol, TypeAlias

JSONScalar: TypeAlias = str | int | float | bool | None
JSONValue: TypeAlias = JSONScalar | list["JSONValue"] | dict[str, "JSONValue"]
MessageRole: TypeAlias = Literal["system", "developer", "user", "assistant", "tool"]


@dataclass(frozen=True)
class Message:
    role: MessageRole
    content: str


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: Mapping[str, JSONValue]


@dataclass(frozen=True)
class ToolCall:
    call_id: str
    name: str
    arguments: Mapping[str, JSONValue]


@dataclass(frozen=True)
class ToolResult:
    call_id: str
    name: str
    result: JSONValue


@dataclass(frozen=True)
class ExecutionRequest:
    scenario_id: str
    messages: tuple[Message, ...]
    tools: tuple[ToolSpec, ...] = ()
    tool_results: tuple[ToolResult, ...] = ()
    output_schema: Mapping[str, JSONValue] | None = None


@dataclass(frozen=True)
class TokenUsage:
    input_tokens: int | None = None
    output_tokens: int | None = None
    cached_tokens: int | None = None


@dataclass(frozen=True)
class ExecutionResult:
    answer_text: str | None
    finish_reason: str | None
    tool_calls: tuple[ToolCall, ...]
    tool_results: tuple[ToolResult, ...]
    usage: TokenUsage
    elapsed_ms: float
    model_call_count: int
    tool_execution_count: int


@dataclass(frozen=True)
class Scenario:
    scenario_id: str
    description: str
    request: ExecutionRequest


@dataclass(frozen=True)
class EvaluationRecord:
    run_id: str
    scenario_id: str
    adapter: str
    repetition: int
    status: str
    response_text: str | None
    usage: TokenUsage
    elapsed_ms: float | None
    wall_time_ms: float | None
    model_call_count: int
    tool_execution_count: int
    exact_match: bool | None
    normalized_match: bool | None
    similarity: float | None
    first_difference: int | None


class ProviderError(Exception):
    """Raised when an adapter cannot complete a provider request."""


class Provider(Protocol):
    def execute(self, request: ExecutionRequest) -> ExecutionResult: ...
