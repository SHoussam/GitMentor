"""Verification layer for AI provider configurations."""

from gitmentor.llm.base import VerificationResult
from gitmentor.llm.registry import get_provider


def verify_provider(
    provider: str,
    model: str,
    api_key: str = "",
    base_url: str = "",
) -> VerificationResult:
    """Verify an AI provider configuration by performing a live test request.

    Args:
        provider: Provider identifier (e.g. 'gemini', 'openai', 'anthropic', 'ollama').
        model: Model identifier.
        api_key: Provider API key.
        base_url: Optional base URL endpoint.

    Returns:
        VerificationResult with success status, details, and optional error type.
    """
    provider_inst = get_provider(provider)
    if not provider_inst:
        return VerificationResult(
            success=False,
            provider=provider,
            model=model,
            message=f"✗ Provider '{provider}' is not supported.",
            error_type="unknown_provider",
        )

    if not model or not model.strip():
        return VerificationResult(
            success=False,
            provider=provider,
            model="",
            message="✗ Model name must not be empty.",
            error_type="invalid_model",
        )

    if provider_inst.is_cloud and not api_key:
        return VerificationResult(
            success=False,
            provider=provider,
            model=model,
            message="✗ API key is required for cloud providers.",
            error_type="auth_error",
        )

    return provider_inst.verify(model=model.strip(), api_key=api_key.strip(), base_url=base_url.strip())
