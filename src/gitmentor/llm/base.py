"""Base types and abstract provider interface for GitMentor LLM system."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class ModelInfo:
    """Represents metadata about an available AI model."""
    id: str
    display_name: str
    recommended: bool = False
    description: str = ""


@dataclass
class VerificationResult:
    """Structured result from verifying an AI provider configuration."""
    success: bool
    provider: str
    model: str
    message: str
    error_type: Optional[str] = None


class BaseProvider(ABC):
    """Abstract base class for all AI providers in GitMentor."""
    id: str
    display_name: str
    is_cloud: bool = True
    default_base_url: str = ""

    @abstractmethod
    def list_models(self, api_key: Optional[str] = None, base_url: str = "") -> List[ModelInfo]:
        """Retrieve available models for this provider."""
        pass

    @abstractmethod
    def verify(self, model: str, api_key: str = "", base_url: str = "") -> VerificationResult:
        """Verify API key, model availability, and network reachability."""
        pass

    @abstractmethod
    def generate(self, prompt: str, model: str, api_key: str = "", base_url: str = "") -> str:
        """Generate text output using the provider."""
        pass
