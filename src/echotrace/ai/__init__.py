"""Opt-in provider-neutral AI advisory interfaces."""
from .base import AIError, AIResponse
from .providers import GeminiProvider, OllamaProvider, OpenAICompatibleProvider
__all__ = ["AIError", "AIResponse", "GeminiProvider", "OllamaProvider", "OpenAICompatibleProvider"]
