"""Valid CopilotEmptyProvider fixture (C-04)."""

import copilot

from empty_mode_eval.config import load_config
from empty_mode_eval.contracts import ExecutionRequest, ExecutionResult


class CopilotEmptyProvider:
    pass
