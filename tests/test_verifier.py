"""Unit tests for AI provider verification, model discovery, and error handling."""

from unittest.mock import MagicMock, patch
import pytest

from gitmentor.llm import (
    verify_provider,
    list_models,
    get_provider,
    list_providers,
    VerificationResult,
    ModelInfo,
)


def test_list_providers():
    providers = list_providers()
    provider_ids = [p.id for p in providers]
    assert "gemini" in provider_ids
    assert "openai" in provider_ids
    assert "anthropic" in provider_ids
    assert "ollama" in provider_ids
    assert "lmstudio" in provider_ids
    assert "openrouter" in provider_ids


def test_list_models_default():
    models = list_models("gemini")
    assert len(models) > 0
    assert any(m.recommended for m in models)
    assert models[0].id == "gemini-2.0-flash"


def test_list_models_unknown_provider():
    models = list_models("non_existent_provider")
    assert models == []


def test_verify_provider_unknown_provider():
    res = verify_provider("non_existent_provider", "some-model", "some-key")
    assert not res.success
    assert res.error_type == "unknown_provider"
    assert "not supported" in res.message


def test_verify_provider_empty_model():
    res = verify_provider("gemini", "", "some-key")
    assert not res.success
    assert res.error_type == "invalid_model"


def test_verify_provider_cloud_missing_key():
    res = verify_provider("openai", "gpt-4o", "")
    assert not res.success
    assert res.error_type == "auth_error"
    assert "API key is required" in res.message


def test_verify_gemini_success():
    provider = get_provider("gemini")
    mock_client = MagicMock()
    mock_resp = MagicMock()
    mock_resp.text = "OK"
    mock_client.models.generate_content.return_value = mock_resp

    with patch("google.genai.Client", return_value=mock_client):
        res = provider.verify("gemini-2.5-flash", api_key="valid-key")
        assert res.success
        assert "Connected successfully" in res.message


def test_verify_gemini_auth_error_with_space():
    provider = get_provider("gemini")

    with patch("google.genai.Client", side_effect=Exception("API key not valid. Please pass a valid API key.")):
        res = provider.verify("gemini-2.5-flash", api_key="invalid-key")
        assert not res.success
        assert res.error_type == "auth_error"
        assert "Invalid API key" in res.message


def test_verify_openai_model_not_found():
    provider = get_provider("openai")

    with patch("openai.OpenAI") as mock_openai_cls:
        mock_instance = MagicMock()
        mock_instance.chat.completions.create.side_effect = Exception("The model 'gpt-invalid' does not exist (404)")
        mock_openai_cls.return_value = mock_instance

        res = provider.verify("gpt-invalid", api_key="valid-key")
        assert not res.success
        assert res.error_type == "model_not_found"
        assert 'Model "gpt-invalid" was not found' in res.message


def test_verify_anthropic_timeout():
    provider = get_provider("anthropic")

    with patch("anthropic.Anthropic") as mock_anthropic_cls:
        mock_instance = MagicMock()
        mock_instance.messages.create.side_effect = Exception("Request timed out after 15 seconds")
        mock_anthropic_cls.return_value = mock_instance

        res = provider.verify("claude-3-5-sonnet-latest", api_key="valid-key")
        assert not res.success
        assert res.error_type == "timeout"
        assert "Request timed out" in res.message


def test_verify_ollama_network_error():
    provider = get_provider("ollama")

    with patch("httpx.post", side_effect=Exception("Connection refused / network unreachable")):
        res = provider.verify("llama3", api_key="")
        assert not res.success
        assert res.error_type == "network_error"
        assert "Unable to reach the provider" in res.message


def test_verify_lmstudio():
    provider = get_provider("lmstudio")
    assert provider.is_cloud is False
    assert provider.default_base_url == "http://127.0.0.1:1234/v1"

    with patch("openai.OpenAI") as mock_openai_cls:
        mock_instance = MagicMock()
        mock_resp = MagicMock()
        mock_resp.choices = [MagicMock()]
        mock_instance.chat.completions.create.return_value = mock_resp
        mock_openai_cls.return_value = mock_instance

        res = provider.verify("local-model")
        assert res.success
