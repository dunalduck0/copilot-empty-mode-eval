"""Invalid copilot_empty importing direct_responses (violates A-02)."""

from . import direct_responses


class CopilotEmptyProvider:
    pass
