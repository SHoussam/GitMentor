import json
import urllib.request
from urllib.error import URLError, HTTPError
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
    except HTTPError as e:
        if e.code == 401:
            from rich.console import Console
            import sys
            Console().print(
                "\n[bold yellow]⚠️ LM Studio Authentication Required[/bold yellow]\n"
                "Disable Authentication in LM Studio: Go to the Local Server (<->) tab in LM Studio, "
                "look at the server settings on the right panel, and turn off \"Require API Key\" or \"Authentication\". "
                "Once disabled, run gitr config again and it will instantly detect your models.\n"
            )
            sys.exit(1)
    except (URLError, Exception):
        pass

    return available_models