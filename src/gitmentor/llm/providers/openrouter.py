"""OpenRouter provider implementation for GitMentor."""

from typing import List, Optional
import httpx
from gitmentor.llm.base import BaseProvider, ModelInfo, VerificationResult


class OpenRouterProvider(BaseProvider):
    id = "openrouter"
    display_name = "OpenRouter"
    is_cloud = True

    DEFAULT_MODELS = [
        ModelInfo("anthropic/claude-3.5-sonnet", "Claude 3.5 Sonnet", recommended=True),
        ModelInfo("openai/gpt-4o", "GPT-4o"),
        ModelInfo("google/gemini-2.5-flash", "Gemini 2.5 Flash"),
        ModelInfo("meta-llama/llama-3.3-70b-instruct", "Llama 3.3 70B Instruct"),
    ]

    def list_models(self, api_key: Optional[str] = None, base_url: str = "") -> List[ModelInfo]:
        if api_key:
            api_key = api_key.strip().strip('"').strip("'")
        try:
            headers = {}
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"

            resp = httpx.get("https://openrouter.ai/api/v1/models", headers=headers, timeout=5.0)
            if resp.status_code == 200:
                data = resp.json()
                models_data = data.get("data", [])
                if models_data:
                    discovered = []
                    rec_set = False
                    for m in models_data[:30]:  # Limit top 30 models
                        m_id = m.get("id", "")
                        name = m.get("name", m_id)
                        if m_id:
                            is_rec = (
                                "claude-3.5-sonnet" in m_id or "claude-3-5-sonnet" in m_id
                            ) and not rec_set
                            if is_rec:
                                rec_set = True
                            discovered.append(ModelInfo(id=m_id, display_name=f"{name} ({m_id})", recommended=is_rec))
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

            client = openai.OpenAI(
                api_key=api_key,
                base_url=base_url or "https://openrouter.ai/api/v1",
                timeout=15.0,
            )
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
                or "no auth" in err_str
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
        client = openai.OpenAI(
            api_key=api_key,
            base_url=base_url or "https://openrouter.ai/api/v1",
        )
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
        )
        return response.choices[0].message.content or ""
