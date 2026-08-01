import json
import urllib.request
from urllib.error import URLError
from typing import Dict, List

def detect_local_models() -> Dict[str, List[str]]:
    """
    Pings both Ollama and LM Studio APIs to detect downloaded models.
    Returns a dictionary mapping the provider to a list of model names.
    """
    available_models = {"Ollama": [], "LM Studio": []}

    # 1. Detect Ollama
    try:
        req = urllib.request.Request("http://127.0.0.1:11434/api/tags")
        with urllib.request.urlopen(req, timeout=1.5) as response:
            data = json.loads(response.read().decode('utf-8'))
            available_models["Ollama"] = [m.get("name") for m in data.get("models", [])]
    except (URLError, Exception):
        pass

    # 2. Detect LM Studio (Uses standard v1/models endpoint)
    try:
        req = urllib.request.Request("http://127.0.0.1:1234/v1/models")
        with urllib.request.urlopen(req, timeout=1.5) as response:
            data = json.loads(response.read().decode('utf-8'))
            available_models["LM Studio"] = [m.get("id") for m in data.get("data", [])]
    except (URLError, Exception):
        pass

    return available_models