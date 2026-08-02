"""Ollama provider implementation for GitMentor."""

from typing import List, Optional
import httpx
from gitmentor.llm.base import BaseProvider, ModelInfo, VerificationResult


class OllamaProvider(BaseProvider):
    id = "ollama"
    display_name = "Ollama"
    is_cloud = False

    DEFAULT_BASE_URL = "http://localhost:11434"
    default_base_url = "http://localhost:11434"
    DEFAULT_MODELS = [
        ModelInfo("llama3", "Llama 3", recommended=True),
        ModelInfo("mistral", "Mistral"),
        ModelInfo("codellama", "CodeLlama"),
    ]

    def _resolve_url(self, base_url: str = "") -> str:
        url = (base_url or self.DEFAULT_BASE_URL).rstrip("/")
        if url.endswith("/v1"):
            url = url[:-3]
        return url

    def list_models(self, api_key: Optional[str] = None, base_url: str = "") -> List[ModelInfo]:
        endpoint = self._resolve_url(base_url)
        try:
            resp = httpx.get(f"{endpoint}/api/tags", timeout=5.0)
            if resp.status_code == 200:
                data = resp.json()
                models_data = data.get("models", [])
                if models_data:
                    discovered = []
                    rec_set = False
                    for m in models_data:
                        name = m.get("name", "")
                        if name:
                            is_rec = ("llama" in name.lower()) and not rec_set
                            if is_rec:
                                rec_set = True
                            discovered.append(ModelInfo(id=name, display_name=f"Ollama ({name})", recommended=is_rec))
                    if discovered:
                        return discovered
        except Exception:
            pass

        return self.DEFAULT_MODELS

    def verify(self, model: str, api_key: str = "", base_url: str = "") -> VerificationResult:
        endpoint = self._resolve_url(base_url)
        try:
            resp = httpx.post(
                f"{endpoint}/api/generate",
                json={"model": model, "prompt": "Reply only with: OK", "stream": False},
                timeout=10.0,
            )
            if resp.status_code == 200:
                return VerificationResult(
                    success=True,
                    provider=self.display_name,
                    model=model,
                    message="✓ Connected successfully",
                )
            if resp.status_code == 404:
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
        except Exception as e:
            err_str = str(e).lower()
            if isinstance(e, httpx.TimeoutException) or "timeout" in err_str:
                return VerificationResult(
                    success=False,
                    provider=self.display_name,
                    model=model,
                    message="✗ Request timed out.",
                    error_type="timeout",
                )
            if isinstance(e, (httpx.ConnectError, httpx.RequestError)) or "connection" in err_str or "network" in err_str or "refused" in err_str or "reach" in err_str:
                return VerificationResult(
                    success=False,
                    provider=self.display_name,
                    model=model,
                    message="✗ Unable to reach the provider.",
                    error_type="network_error",
                )
            return VerificationResult(
                success=False,
                provider=self.display_name,
                model=model,
                message="✗ The provider returned an unexpected response.",
                error_type="unexpected_error",
            )

    def generate(self, prompt: str, model: str, api_key: str = "", base_url: str = "") -> str:
        endpoint = self._resolve_url(base_url)
        resp = httpx.post(
            f"{endpoint}/api/generate",
            json={"model": model, "prompt": prompt, "stream": False},
            timeout=60.0,
        )
        if resp.status_code == 200:
            return resp.json().get("response", "")
        return ""
