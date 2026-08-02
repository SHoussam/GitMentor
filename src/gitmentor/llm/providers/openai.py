"""OpenAI provider implementation for GitMentor."""

from typing import List, Optional
from gitmentor.llm.base import BaseProvider, ModelInfo, VerificationResult


class OpenAIProvider(BaseProvider):
    id = "openai"
    display_name = "OpenAI"
    is_cloud = True

    DEFAULT_MODELS = [
        ModelInfo("gpt-4o", "GPT-4o", recommended=True),
        ModelInfo("gpt-4o-mini", "GPT-4o Mini"),
        ModelInfo("o3-mini", "o3 Mini"),
        ModelInfo("gpt-4-turbo", "GPT-4 Turbo"),
    ]

    def list_models(self, api_key: Optional[str] = None, base_url: str = "") -> List[ModelInfo]:
        if api_key:
            api_key = api_key.strip().strip('"').strip("'")
        if not api_key:
            return self.DEFAULT_MODELS

        try:
            import openai
            client = openai.OpenAI(api_key=api_key, base_url=base_url or None)
            models_res = client.models.list()
            discovered = []
            rec_set = False

            for m in models_res.data:
                m_id = getattr(m, "id", str(m))
                if m_id.startswith(("gpt-", "o1", "o3")):
                    is_rec = (m_id == "gpt-4o") and not rec_set
                    if is_rec:
                        rec_set = True
                    discovered.append(ModelInfo(id=m_id, display_name=f"OpenAI ({m_id})", recommended=is_rec))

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
            import openai

            client = openai.OpenAI(api_key=api_key, base_url=base_url or None, timeout=15.0)
            response = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": "Reply only with: OK"}],
                max_tokens=10,
            )

            if response and response.choices:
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
                or "invalid_api_key" in err_str
                or "api_key" in err_str
                or "api key" in err_str
                or "unauthorized" in err_str
                or "401" in err_str
                or "403" in err_str
            ):
                return VerificationResult(
                    success=False,
                    provider=self.display_name,
                    model=model,
                    message="✗ Invalid API key.",
                    error_type="auth_error",
                )
            if "notfound" in err_type_name or "model_not_found" in err_str or "404" in err_str or "does not exist" in err_str:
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
        import openai
        api_key = (api_key or "").strip().strip('"').strip("'")
        client = openai.OpenAI(api_key=api_key, base_url=base_url or None)
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
        )
        return response.choices[0].message.content or ""
