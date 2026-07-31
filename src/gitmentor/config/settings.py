from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Settings:
    """GitMentor configuration settings."""
    provider: str = "ollama"
    model: str = "llama3"
    api_key: Optional[str] = None
    endpoint: Optional[str] = None
    system_prompt_profile: str = "default"


default_settings = Settings()
