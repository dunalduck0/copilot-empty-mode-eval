"""Invalid copilot_default importing sibling providers (violates A-02)."""

from . import copilot_empty
from empty_mode_eval.providers.direct_responses import DirectResponsesProvider


class CopilotDefaultProvider:
    pass
