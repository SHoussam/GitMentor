import json
import urllib.request
from urllib.error import URLError
from typing import Dict, List, Any
import questionary

from gitmentor.config.settings import load_config, save_config


def detect_local_models() -> Dict[str, List[str]]:
    """
    Pings both Ollama and LM Studio APIs to detect downloaded local models.
    """
    available_models = {"Ollama": [], "LM Studio": []}

    # 1. Detect Ollama (Port 11434)
    try:
        req = urllib.request.Request("http://127.0.0.1:11434/api/tags")
        with urllib.request.urlopen(req, timeout=1.5) as response:
            data = json.loads(response.read().decode('utf-8'))
            available_models["Ollama"] = [m.get("name") for m in data.get("models", [])]
    except (URLError, Exception):
        pass

    # 2. Detect LM Studio (Port 1234 OpenAI-compatible endpoint)
    try:
        req = urllib.request.Request("http://127.0.0.1:1234/v1/models")
        with urllib.request.urlopen(req, timeout=1.5) as response:
            data = json.loads(response.read().decode('utf-8'))
            available_models["LM Studio"] = [m.get("id") for m in data.get("data", [])]
    except (URLError, Exception):
        pass

    return available_models


def run_setup_wizard() -> Dict[str, Any]:
    """Guides the user through an interactive step-by-step configuration wizard."""
    print("\n--- GitMentor AI Setup Wizard ---")

    deployment = questionary.select(
        "Is this a Local or Cloud model?",
        choices=["Local (Ollama / LM Studio)", "Cloud (OpenAI / Anthropic / Gemini)"]
    ).ask()

    if deployment is None:
        return {}

    if "Local" in deployment:
        detected = detect_local_models()
        local_choices = []

        for provider, models in detected.items():
            for m in models:
                local_choices.append(f"{provider} -> {m}")

        local_choices.append("Manual entry")

        selected_local = questionary.select(
            "Select a detected local model or enter manually:",
            choices=local_choices
        ).ask()

        if selected_local == "Manual entry":
            provider = questionary.select("Select Provider:", choices=["ollama", "lm-studio"]).ask()
            model_name = questionary.text("Enter model name (e.g. llama3):").ask()
        elif selected_local:
            prov_raw, model_name = selected_local.split(" -> ")
            provider = "ollama" if prov_raw == "Ollama" else "lm-studio"
        else:
            return {}

        api_key = ""
        base_url = "http://127.0.0.1:11434/v1" if provider == "ollama" else "http://127.0.0.1:1234/v1"

    else:
        provider = questionary.select(
            "Select Cloud Provider:",
            choices=["openai", "anthropic", "gemini"]
        ).ask()

        if not provider:
            return {}

        model_name = questionary.text("Enter model name (e.g., gpt-4o, claude-3-5-sonnet):").ask()
        api_key = questionary.password(f"Enter your {provider} API Key:").ask()
        base_url = ""

    return {
        "ai_provider": provider,
        "ai_model": model_name,
        "api_key": api_key or "",
        "ai_base_url": base_url
    }


def handle_interactive_config() -> None:
    """Manages switching, adding, and deleting LLM configurations via keyboard inputs."""
    config = load_config()

    # Check if a model is already configured
    current_provider = config.get("ai_provider")
    current_model = config.get("ai_model")

    if not current_provider or not current_model:
        print("\nNo LLM configured yet. Let's set one up!")
        new_conf = run_setup_wizard()
        if new_conf:
            save_config(new_conf)
            print("\n✔ Configuration saved successfully!")
        return

    # Interactive Menu to switch, add, or delete
    choices = [
        f"🟢 Current Active: [{current_provider}] {current_model}",
        questionary.Separator(),
        "➕ Add / Reconfigure a new LLM",
        "❌ Exit"
    ]

    action = questionary.select(
        "GitMentor Config Menu (Use arrow keys):",
        choices=choices,
        use_indicator=True
    ).ask()

    if action == "➕ Add / Reconfigure a new LLM":
        new_conf = run_setup_wizard()
        if new_conf:
            save_config(new_conf)
            print("\n✔ Configuration updated successfully!")