"""AI Providers module initialization and auto-registration."""

from gitmentor.llm.registry import register_provider
from gitmentor.llm.providers.gemini import GeminiProvider
from gitmentor.llm.providers.openai import OpenAIProvider
from gitmentor.llm.providers.anthropic import AnthropicProvider
from gitmentor.llm.providers.ollama import OllamaProvider
from gitmentor.llm.providers.lmstudio import LMStudioProvider
from gitmentor.llm.providers.openrouter import OpenRouterProvider

register_provider(GeminiProvider())
register_provider(OpenAIProvider())
register_provider(AnthropicProvider())
register_provider(OllamaProvider())
register_provider(LMStudioProvider())
register_provider(OpenRouterProvider())
