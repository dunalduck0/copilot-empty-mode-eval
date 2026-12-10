"""Invalid copilot_default importing OpenAI and Azure Identity SDKs (violates A-02)."""

import openai
import azure.identity


class CopilotDefaultProvider:
    pass
