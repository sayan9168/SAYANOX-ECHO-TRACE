"""Common AI response and error types."""
from dataclasses import dataclass

class AIError(ValueError):
    """Invalid provider configuration or response."""

@dataclass(frozen=True)
class AIResponse:
    provider: str
    model: str
    text: str
    advisory_only: bool = True
