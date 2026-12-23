"""Configuration management: load and save ``~/.gitmentor.json`` safely.

The config file can contain an AI provider API key, so it is treated as a
secret:

* writes are atomic (temp file in the same directory, then ``os.replace``)
  so a crash can never leave a truncated/corrupt config behind,
* the file is kept at ``0600`` (owner read/write only), on both load and save,
* ``GITMENTOR_API_KEY`` and per-provider ``GITMENTOR_<PROVIDER>_API_KEY``
  environment variables override the stored key,
* unreadable or corrupt files fall back to ``DEFAULT_CONFIG`` instead of
  raising.
"""
import json
import os
import stat
import tempfile
from pathlib import Path
from typing import Dict, Any, Optional

# Save config in the user's home directory so it persists globally
CONFIG_FILE_PATH = Path.home() / ".gitmentor.json"

# Owner-only permissions for the config file (it may hold an API key)
CONFIG_FILE_MODE = 0o600

# Environment variable that overrides the stored API key for any provider
API_KEY_ENV_VAR = "GITMENTOR_API_KEY"

DEFAULT_CONFIG = {
    "ai_provider": "",       # e.g., ollama, openai, gemini, anthropic
    "ai_model": "",          # e.g., llama3, gpt-4o
    "api_key": "",           # Required for cloud, optional for local
    "ai_base_url": ""        # Optional, used for local/custom endpoints
}


def _provider_api_key_env_var(provider: str) -> str:
    """Return the per-provider override var, e.g. ``GITMENTOR_OPENAI_API_KEY``."""
    provider = (provider or "").strip().upper()
    if not provider:
        return ""
    return f"GITMENTOR_{provider}_API_KEY"


def _api_key_from_env(config: Dict[str, Any]) -> str:
    """Return the API key from the environment, preferring the per-provider var."""
    provider_var = _provider_api_key_env_var(config.get("ai_provider", ""))
    for var in (provider_var, API_KEY_ENV_VAR):
        if not var:
            continue
        value = os.environ.get(var, "").strip()
        if value:
            return value
    return ""


def tighten_permissions(path: Optional[Path] = None) -> None:
    """Best-effort chmod 0600 on the config file. Never raises."""
    target = path if path is not None else CONFIG_FILE_PATH
    try:
        if target.exists():
            target.chmod(CONFIG_FILE_MODE)
    except OSError:
        # Permissions are a hardening step, not a correctness requirement.
        pass


def load_config() -> Dict[str, Any]:
    """Load configuration from the home directory, or return defaults.

    Falls back to ``DEFAULT_CONFIG`` if the file is missing, corrupt, or
    unreadable. Tightens permissions on an existing file and lets the
    environment override the stored API key.
    """
    tighten_permissions()

    if not CONFIG_FILE_PATH.exists():
        config = DEFAULT_CONFIG.copy()
    else:
        try:
            with open(CONFIG_FILE_PATH, "r", encoding="utf-8") as f:
                user_config = json.load(f)
            if not isinstance(user_config, dict):
                user_config = {}
            # Merge defaults with user config to ensure all keys exist
            config = {**DEFAULT_CONFIG, **user_config}
        except (json.JSONDecodeError, OSError):
            config = DEFAULT_CONFIG.copy()

    env_api_key = _api_key_from_env(config)
    if env_api_key:
        config["api_key"] = env_api_key

    return config


def save_config(config: Dict[str, Any]) -> None:
    """Save the configuration dictionary to the home directory.

    Writes atomically (temp file + ``os.replace``) with ``0600`` permissions
    so a partially written or world-readable config can never appear.
    """
    CONFIG_FILE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tighten_permissions()

    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{CONFIG_FILE_PATH.name}.",
        suffix=".tmp",
        dir=str(CONFIG_FILE_PATH.parent),
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=4)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp_path, CONFIG_FILE_MODE)
        os.replace(tmp_path, CONFIG_FILE_PATH)
    except BaseException:
        # Never leave a stray temp file behind on failure.
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise

    # Re-assert on the final path (os.replace preserves the temp file's mode,
    # but be explicit in case the target already existed with looser rights).
    tighten_permissions()


def file_mode() -> int:
    """Return the current permission bits of the config file (0 if missing)."""
    try:
        return stat.S_IMODE(CONFIG_FILE_PATH.stat().st_mode)
    except OSError:
        return 0
