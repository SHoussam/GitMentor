"""Anthropic provider implementation for GitMentor."""

from typing import List, Optional
from gitmentor.llm.base import BaseProvider, ModelInfo, VerificationResult


class AnthropicProvider(BaseProvider):
    id = "anthropic"
    display_name = "Anthropic"
    is_cloud = True

    DEFAULT_MODELS = [
        ModelInfo("claude-3-5-sonnet-latest", "Claude 3.5 Sonnet", recommended=True),
        ModelInfo("claude-3-5-haiku-latest", "Claude 3.5 Haiku"),
        ModelInfo("claude-3-opus-latest", "Claude 3 Opus"),
    ]

    def list_models(self, api_key: Optional[str] = None, base_url: str = "") -> List[ModelInfo]:
        if api_key:
            api_key = api_key.strip().strip('"').strip("'")
        if not api_key:
            return self.DEFAULT_MODELS

        try:
            import anthropic
            client = anthropic.Anthropic(api_key=api_key)
            models_res = client.models.list()
            discovered = []
            rec_set = False

            for m in models_res.data:
                m_id = getattr(m, "id", str(m))
                if "claude" in m_id.lower():
                    is_rec = ("3-5-sonnet" in m_id) and not rec_set
                    if is_rec:
                        rec_set = True
                    discovered.append(ModelInfo(id=m_id, display_name=f"Anthropic ({m_id})", recommended=is_rec))

            if discovered:
                return discovered
        except Exception:
            pass

        return self.DEFAULT_MODELS

    def verify(self, model: str, api_key: str = "", base_url: str = "") -> VerificationResult:
        api_key = (api_key or "").strip().strip('"').strip("'")
        model = (model or "").strip()

        if not api_key:
            return VerificationResult(
                success=False,
                provider=self.display_name,
                model=model,
                message="✗ Invalid API key.",
                error_type="auth_error",
            )

        try:
            import anthropic

            client = anthropic.Anthropic(api_key=api_key, timeout=15.0)
            response = client.messages.create(
                model=model,
                max_tokens=10,
                messages=[{"role": "user", "content": "Reply only with: OK"}],
            )

            if response and response.content:
                return VerificationResult(
                    success=True,
                    provider=self.display_name,
                    model=model,
                    message="✓ Connected successfully",
                )
            return VerificationResult(
                success=False,
                provider=self.display_name,
                model=model,
                message="✗ The provider returned an empty response.",
                error_type="unexpected_error",
            )

        except Exception as e:
            err_str = str(e).lower()
            err_type_name = type(e).__name__.lower()

            if (
                "authentication" in err_type_name
                or "api_key" in err_str
                or "api key" in err_str
                or "x-api-key" in err_str
                or "unauthorized" in err_str
                or "permission" in err_str
                or "401" in err_str
                or "403" in err_str
                or "authentication_error" in err_str
            ):
                return VerificationResult(
                    success=False,
                    provider=self.display_name,
                    model=model,
                    message="✗ Invalid API key.",
                    error_type="auth_error",
                )
            if "notfound" in err_type_name or "not_found" in err_str or "404" in err_str:
                return VerificationResult(
                    success=False,
                    provider=self.display_name,
                    model=model,
                    message=f'✗ Model "{model}" was not found.',
                    error_type="model_not_found",
                )
            if "timeout" in err_type_name or "timed out" in err_str:
                return VerificationResult(
                    success=False,
                    provider=self.display_name,
                    model=model,
                    message="✗ Request timed out.",
                    error_type="timeout",
                )
            if "connection" in err_type_name or "reach" in err_str or "network" in err_str or "refused" in err_str:
                return VerificationResult(
                    success=False,
                    provider=self.display_name,
                    model=model,
                    message="✗ Unable to reach the provider.",
                    error_type="network_error",
                )
            display_err = str(e)
            if len(display_err) > 80:
                display_err = display_err[:77] + "..."
            return VerificationResult(
                success=False,
                provider=self.display_name,
                model=model,
                message=f"✗ Provider error: {display_err}",
                error_type="unexpected_error",
            )

    def generate(self, prompt: str, model: str, api_key: str = "", base_url: str = "") -> str:
        import anthropic
        api_key = (api_key or "").strip().strip('"').strip("'")
        client = anthropic.Anthropic(api_key=api_key)
        response = client.messages.create(
            model=model,
            max_tokens=1024,
            messages=[{"role": "user", "content": prompt}],
        )
        return response.content[0].text if response.content else ""
