"""GitMentor LLM Module."""

# Ensure provider implementations are loaded and registered
import gitmentor.llm.providers  # noqa: F401

from gitmentor.llm.base import BaseProvider, ModelInfo, VerificationResult
from gitmentor.llm.registry import get_provider, list_providers
from gitmentor.llm.verifier import verify_provider
from gitmentor.llm.discovery import list_models

__all__ = [
    "BaseProvider",
    "ModelInfo",
    "VerificationResult",
    "get_provider",
    "list_providers",
    "verify_provider",
    "list_models",
]
