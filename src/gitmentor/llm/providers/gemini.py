"""Gemini provider implementation for GitMentor."""

from typing import List, Optional
from gitmentor.llm.base import BaseProvider, ModelInfo, VerificationResult


class GeminiProvider(BaseProvider):
    id = "gemini"
    display_name = "Gemini"
    is_cloud = True

    DEFAULT_MODELS = [
        ModelInfo("gemini-2.0-flash", "Gemini 2.0 Flash", recommended=True),
        ModelInfo("gemini-1.5-flash", "Gemini 1.5 Flash"),
        ModelInfo("gemini-1.5-pro", "Gemini 1.5 Pro"),
        ModelInfo("gemini-2.0-flash-lite", "Gemini 2.0 Flash Lite"),
        ModelInfo("gemini-1.5-flash-8b", "Gemini 1.5 Flash 8B"),
    ]

    def list_models(self, api_key: Optional[str] = None, base_url: str = "") -> List[ModelInfo]:
        if api_key:
            api_key = api_key.strip().strip('"').strip("'")
        if not api_key:
            return self.DEFAULT_MODELS

        try:
            from google import genai
            client = genai.Client(api_key=api_key)
            discovered = []
            rec_set = False

            for m in client.models.list():
                m_id = m.name.replace("models/", "") if hasattr(m, "name") and m.name else str(m)
                if "gemini" in m_id.lower() and not m_id.endswith(("-exp", "-latest", "-tuning")):
                    is_rec = ("2.0-flash" in m_id) and not rec_set
                    if is_rec:
                        rec_set = True
                    discovered.append(ModelInfo(id=m_id, display_name=f"Gemini ({m_id})", recommended=is_rec))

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
            from google import genai

            client = genai.Client(api_key=api_key)
            response = client.models.generate_content(
                model=model,
                contents="Reply only with: OK",
            )

            if response:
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
            err_msg = str(getattr(e, "message", str(e))).lower()
            err_str = str(e).lower()
            err_code = getattr(e, "code", None)

            # 1. Model not found
            if err_code == 404 or "not found" in err_msg or "not_found" in err_str:
                return VerificationResult(
                    success=False,
                    provider=self.display_name,
                    model=model,
                    message=f'✗ Model "{model}" was not found or is unsupported.',
                    error_type="model_not_found",
                )

            # 2. API key / Auth error
            if (
                err_code in (401, 403)
                or "api key" in err_msg
                or "api_key" in err_msg
                or "unauthorized" in err_msg
                or "unauthenticated" in err_msg
                or "permission" in err_msg
                or ("400" in err_str and "api key" in err_msg)
                or ("invalid" in err_msg and "key" in err_msg)
            ):
                return VerificationResult(
                    success=False,
                    provider=self.display_name,
                    model=model,
                    message="✗ Invalid API key.",
                    error_type="auth_error",
                )

            # 3. Quota / Rate limit
            if err_code == 429 or "quota" in err_msg or "rate" in err_msg or "resource_exhausted" in err_str:
                return VerificationResult(
                    success=False,
                    provider=self.display_name,
                    model=model,
                    message="✗ API key quota exceeded or rate limit reached.",
                    error_type="auth_error",
                )

            # 4. Timeout
            if "timeout" in err_str or "timed out" in err_str:
                return VerificationResult(
                    success=False,
                    provider=self.display_name,
                    model=model,
                    message="✗ Request timed out.",
                    error_type="timeout",
                )

            # 5. Connection error
            if "connection" in err_str or "reach" in err_str or "network" in err_str or "refused" in err_str:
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
        from google import genai
        api_key = (api_key or "").strip().strip('"').strip("'")
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(model=model, contents=prompt)
        return response.text if response and hasattr(response, "text") else ""
