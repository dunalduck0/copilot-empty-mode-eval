"""Invalid copilot_empty importing copilot_default (violates A-02)."""

from . import copilot_default


class CopilotEmptyProvider:
    pass
