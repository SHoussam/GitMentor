"""LM Studio provider implementation for GitMentor."""

from typing import List, Optional
import httpx
from gitmentor.llm.base import BaseProvider, ModelInfo, VerificationResult


class LMStudioProvider(BaseProvider):
    id = "lmstudio"
    display_name = "LM Studio"
    is_cloud = False
    default_base_url = "http://127.0.0.1:1234/v1"

    DEFAULT_MODELS = [
        ModelInfo("local-model", "LM Studio Model", recommended=True),
    ]

    def _resolve_url(self, base_url: str = "") -> str:
        url = (base_url or self.default_base_url).rstrip("/")
        if not url.endswith("/v1"):
            url = f"{url}/v1"
        return url

    def list_models(self, api_key: Optional[str] = None, base_url: str = "") -> List[ModelInfo]:
        endpoint = self._resolve_url(base_url)
        try:
            resp = httpx.get(f"{endpoint}/models", timeout=3.0)
            if resp.status_code == 200:
                data = resp.json()
                models_data = data.get("data", [])
                if models_data:
                    discovered = []
                    for idx, m in enumerate(models_data):
                        m_id = m.get("id", "")
                        if m_id:
                            discovered.append(
                                ModelInfo(
                                    id=m_id,
                                    display_name=f"LM Studio ({m_id})",
                                    recommended=(idx == 0),
                                )
                            )
                    if discovered:
                        return discovered
        except Exception:
            pass

        return self.DEFAULT_MODELS

    def verify(self, model: str, api_key: str = "", base_url: str = "") -> VerificationResult:
        endpoint = self._resolve_url(base_url)
        try:
            import openai

            client = openai.OpenAI(
                api_key=api_key or "lm-studio",
                base_url=endpoint,
                timeout=10.0,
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
                message="✗ The provider returned an unexpected response.",
                error_type="unexpected_error",
            )
        except Exception as e:
            err_str = str(e).lower()
            if "timeout" in err_str:
                return VerificationResult(
                    success=False,
                    provider=self.display_name,
                    model=model,
                    message="✗ Request timed out.",
                    error_type="timeout",
                )
            if "connection" in err_str or "refused" in err_str or "reach" in err_str or "connect" in err_str:
                return VerificationResult(
                    success=False,
                    provider=self.display_name,
                    model=model,
                    message="✗ Unable to reach the provider.",
                    error_type="network_error",
                )
            if "not found" in err_str or "404" in err_str:
                return VerificationResult(
                    success=False,
                    provider=self.display_name,
                    model=model,
                    message=f'✗ Model "{model}" was not found.',
                    error_type="model_not_found",
                )
            return VerificationResult(
                success=False,
                provider=self.display_name,
                model=model,
                message="✗ The provider returned an unexpected response.",
                error_type="unexpected_error",
            )

    def generate(self, prompt: str, model: str, api_key: str = "", base_url: str = "") -> str:
        import openai

        endpoint = self._resolve_url(base_url)
        client = openai.OpenAI(
            api_key=api_key or "lm-studio",
            base_url=endpoint,
        )
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
        )
        return response.choices[0].message.content or ""
