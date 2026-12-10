"""Invalid copilot_default importing cli (violates A-01)."""

from empty_mode_eval.cli import main


class CopilotDefaultProvider:
    pass
