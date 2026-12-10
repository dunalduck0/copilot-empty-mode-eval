"""Valid config fixture (C-02) importing only contracts."""

from empty_mode_eval.contracts import ExecutionRequest


def load_config() -> type[ExecutionRequest]:
    return ExecutionRequest
