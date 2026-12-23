"""Tests for secure config storage (TSK-01): permissions, atomic writes,
environment overrides, and corrupt-file fallback."""
import json
import os
import stat
from pathlib import Path

import pytest

from gitmentor.config import settings
from gitmentor.config.settings import (
    DEFAULT_CONFIG,
    file_mode,
    load_config,
    save_config,
)


@pytest.fixture
def config_path(tmp_path, monkeypatch):
    """Point the settings module at a temp config file."""
    path = tmp_path / ".gitmentor.json"
    monkeypatch.setattr(settings, "CONFIG_FILE_PATH", path)
    # Make sure a real environment override never leaks into these tests.
    monkeypatch.delenv(settings.API_KEY_ENV_VAR, raising=False)
    monkeypatch.delenv("GITMENTOR_OPENAI_API_KEY", raising=False)
    return path


# ---------------------------------------------------------------- permissions


def test_save_config_creates_file_with_0600(config_path):
    save_config({**DEFAULT_CONFIG, "ai_provider": "ollama"})

    assert config_path.exists()
    assert file_mode() == 0o600


def test_existing_file_with_loose_permissions_is_tightened_on_load(config_path):
    config_path.write_text(json.dumps({**DEFAULT_CONFIG}), encoding="utf-8")
    config_path.chmod(0o644)
    assert file_mode() == 0o644

    load_config()

    assert file_mode() == 0o600


def test_existing_file_with_loose_permissions_is_tightened_on_save(config_path):
    config_path.write_text(json.dumps({**DEFAULT_CONFIG}), encoding="utf-8")
    config_path.chmod(0o666)

    save_config({**DEFAULT_CONFIG, "ai_model": "llama3"})

    assert file_mode() == 0o600
    assert load_config()["ai_model"] == "llama3"


def test_temp_file_never_world_readable(config_path, monkeypatch):
    """The temp file must already be 0600 before it is renamed into place."""
    seen = {}
    real_replace = os.replace

    def spy_replace(src, dst):
        seen["mode"] = stat.S_IMODE(os.stat(src).st_mode)
        seen["content"] = json.loads(Path(src).read_text(encoding="utf-8"))
        return real_replace(src, dst)

    monkeypatch.setattr(settings.os, "replace", spy_replace)
    save_config({**DEFAULT_CONFIG, "api_key": "sk-secret"})

    assert seen["mode"] == 0o600
    assert seen["content"]["api_key"] == "sk-secret"


# --------------------------------------------------------------- atomic write


def test_save_config_leaves_no_temp_files(config_path, tmp_path):
    save_config({**DEFAULT_CONFIG})

    leftovers = [p for p in tmp_path.iterdir() if p.name != ".gitmentor.json"]
    assert leftovers == []


def test_failed_write_preserves_previous_config(config_path, monkeypatch):
    original = {**DEFAULT_CONFIG, "ai_provider": "ollama", "api_key": "keep-me"}
    save_config(original)

    def boom(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(settings.json, "dump", boom)

    with pytest.raises(OSError):
        save_config({**DEFAULT_CONFIG, "api_key": "new-key"})

    # Previous config untouched, no stray temp file left behind.
    assert json.loads(config_path.read_text(encoding="utf-8")) == original
    leftovers = [p for p in config_path.parent.iterdir() if p.name != config_path.name]
    assert leftovers == []


def test_save_config_roundtrip(config_path):
    payload = {
        **DEFAULT_CONFIG,
        "ai_provider": "gemini",
        "ai_model": "gemini-2.5-flash",
        "api_key": "abc123",
        "ai_base_url": "http://localhost:11434",
    }
    save_config(payload)

    assert load_config() == payload


# ----------------------------------------------------------- env key override


def test_env_api_key_overrides_stored_key(config_path, monkeypatch):
    save_config({**DEFAULT_CONFIG, "ai_provider": "openai", "api_key": "stored"})
    monkeypatch.setenv(settings.API_KEY_ENV_VAR, "from-env")

    assert load_config()["api_key"] == "from-env"


def test_per_provider_env_key_wins_over_generic(config_path, monkeypatch):
    save_config({**DEFAULT_CONFIG, "ai_provider": "openai", "api_key": "stored"})
    monkeypatch.setenv("GITMENTOR_OPENAI_API_KEY", "openai-key")
    monkeypatch.setenv(settings.API_KEY_ENV_VAR, "generic-key")

    assert load_config()["api_key"] == "openai-key"


def test_env_key_ignored_when_stored_key_exists_but_env_unset(config_path):
    save_config({**DEFAULT_CONFIG, "ai_provider": "ollama", "api_key": "stored"})

    assert load_config()["api_key"] == "stored"


def test_blank_env_key_does_not_clobber_stored_key(config_path, monkeypatch):
    save_config({**DEFAULT_CONFIG, "ai_provider": "ollama", "api_key": "stored"})
    monkeypatch.setenv(settings.API_KEY_ENV_VAR, "   ")

    assert load_config()["api_key"] == "stored"


def test_env_key_applies_when_no_config_file_exists(config_path, monkeypatch):
    monkeypatch.setenv(settings.API_KEY_ENV_VAR, "env-only")

    config = load_config()

    assert config["api_key"] == "env-only"
    assert config == {**DEFAULT_CONFIG, "api_key": "env-only"}


def test_unknown_provider_uses_generic_env_var(config_path, monkeypatch):
    save_config({**DEFAULT_CONFIG, "ai_provider": "custom", "api_key": "stored"})
    monkeypatch.setenv(settings.API_KEY_ENV_VAR, "generic-key")

    assert load_config()["api_key"] == "generic-key"


# ----------------------------------------------------------- corrupt fallback


def test_corrupt_json_falls_back_to_defaults(config_path):
    config_path.write_text("{not json", encoding="utf-8")
    config_path.chmod(0o644)

    assert load_config() == DEFAULT_CONFIG
    # Hardening still happens even on a corrupt file.
    assert file_mode() == 0o600


def test_non_dict_json_falls_back_to_defaults(config_path):
    config_path.write_text("[1, 2, 3]", encoding="utf-8")

    assert load_config() == DEFAULT_CONFIG


def test_unreadable_config_falls_back_to_defaults(config_path):
    # A directory at the config path makes open() raise OSError.
    config_path.mkdir()

    assert load_config() == DEFAULT_CONFIG


def test_missing_file_returns_defaults(config_path):
    assert not config_path.exists()
    assert load_config() == DEFAULT_CONFIG


def test_partially_populated_file_is_merged_with_defaults(config_path):
    config_path.write_text(json.dumps({"ai_provider": "ollama"}), encoding="utf-8")

    assert load_config() == {**DEFAULT_CONFIG, "ai_provider": "ollama"}


def test_missing_optional_keys_are_filled(config_path):
    save_config({"ai_provider": "ollama"})

    loaded = load_config()
    assert set(loaded) == set(DEFAULT_CONFIG)
