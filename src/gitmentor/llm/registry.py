"""Central registry for AI providers in GitMentor."""

from typing import Dict, List, Optional
from gitmentor.llm.base import BaseProvider

_PROVIDERS: Dict[str, BaseProvider] = {}


def register_provider(provider: BaseProvider) -> None:
    """Register a provider instance in the global registry."""
    _PROVIDERS[provider.id.lower()] = provider


def get_provider(provider_id: str) -> Optional[BaseProvider]:
    """Retrieve a provider instance by ID."""
    if not provider_id:
        return None
    return _PROVIDERS.get(provider_id.lower())


def list_providers() -> List[BaseProvider]:
    """Return all registered provider instances."""
    return list(_PROVIDERS.values())
