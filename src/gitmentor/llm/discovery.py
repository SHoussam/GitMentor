"""Model discovery layer for AI providers."""

from typing import List, Optional
from gitmentor.llm.base import ModelInfo
from gitmentor.llm.registry import get_provider


def list_models(
    provider: str,
    api_key: Optional[str] = None,
    base_url: str = "",
) -> List[ModelInfo]:
    """Retrieve available models for a given provider.

    Args:
        provider: Provider identifier (e.g. 'gemini', 'openai', 'anthropic', 'ollama').
        api_key: Optional API key if required for live fetching.
        base_url: Optional base URL endpoint.

    Returns:
        List of ModelInfo objects.
    """
    provider_inst = get_provider(provider)
    if not provider_inst:
        return []

    try:
        return provider_inst.list_models(api_key=api_key, base_url=base_url)
    except Exception:
        return []
