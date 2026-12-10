"""Valid contracts fixture (C-01)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ExecutionRequest:
    prompt: str


@dataclass(frozen=True)
class ExecutionResult:
    response_text: str
