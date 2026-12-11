# LLM Provider Abstraction (`src/gitmentor/llm/`)

Provider-agnostic transport layer supporting both local and cloud LLMs behind a single `BaseProvider` interface.

## Modules

| File | Responsibility |
| :--- | :--- |
| `base.py` | `BaseProvider` ABC (`list_models`, `verify`, `generate`), `ModelInfo`, `VerificationResult` |
| `registry.py` | Central provider lookup (`get_provider`, registered provider map) |
| `discovery.py` | Dynamic model listing across cloud and local runtimes |
| `verifier.py` | Live connection test executed before `gitr config` writes credentials to disk |
| `providers/` | Concrete implementations: `ollama.py`, `lmstudio.py`, `gemini.py`, `openai.py`, `anthropic.py`, `openrouter.py` |

## Adding a New Provider

Create a subclass of `BaseProvider` in `src/gitmentor/llm/providers/` and register it in `registry.py`:

```python
from gitmentor.llm.base import BaseProvider, ModelInfo, VerificationResult

class MyProvider(BaseProvider):
    id = "myprovider"
    display_name = "My Provider"
    is_cloud = True

    def list_models(self, api_key=None, base_url=""): ...
    def verify(self, model, api_key="", base_url=""): ...
    def generate(self, prompt, model, api_key="", base_url=""): ...
```
