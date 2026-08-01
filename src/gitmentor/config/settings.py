"""Configuration management module — reserved for future use."""
import json
from pathlib import Path
from typing import Dict, Any

# Save config in the user's home directory so it persists globally
CONFIG_FILE_PATH = Path.home() / ".gitmentor.json"

# src/gitmentor/config/settings.py

DEFAULT_CONFIG = {
    "ai_provider": "",       # e.g., ollama, openai, gemini, anthropic
    "ai_model": "",          # e.g., llama3, gpt-4o
    "api_key": "",           # Required for cloud, optional for local
    "ai_base_url": ""        # Optional, used for local/custom endpoints
}


def load_config() -> Dict[str, Any]:
    """Load configuration from the home directory, or return defaults."""
    if not CONFIG_FILE_PATH.exists():
        return DEFAULT_CONFIG.copy()

    try:
        with open(CONFIG_FILE_PATH, "r", encoding="utf-8") as f:
            user_config = json.load(f)
            # Merge defaults with user config to ensure all keys exist
            return {**DEFAULT_CONFIG, **user_config}
    except json.JSONDecodeError:
        return DEFAULT_CONFIG.copy()


def save_config(config: Dict[str, Any]) -> None:
    """Save the configuration dictionary to the home directory."""
    with open(CONFIG_FILE_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=4)