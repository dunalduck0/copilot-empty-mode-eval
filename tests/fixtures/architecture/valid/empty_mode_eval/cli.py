"""Valid CLI composition root fixture (C-06)."""

from empty_mode_eval.config import load_config
from empty_mode_eval.contracts import ExecutionRequest
from empty_mode_eval.providers.copilot_default import CopilotDefaultProvider
from empty_mode_eval.providers.copilot_empty import CopilotEmptyProvider
from empty_mode_eval.providers.direct_responses import DirectResponsesProvider


def main() -> int:
    return 0
