"""Interactive setup wizard and configuration manager for GitMentor AI."""

from typing import Dict, Any, Optional
import questionary
from rich.console import Console

from gitmentor.config.settings import load_config, save_config
from gitmentor.llm import (
    list_models,
    verify_provider,
    list_providers,
    get_provider,
)

console = Console()


def run_setup_wizard() -> Dict[str, Any]:
    """Guides the user through an interactive step-by-step configuration wizard.

    Flow:
    1. Provider selection
    2. Automatic model discovery (or manual entry fallback)
    3. API Key prompt (masked input)
    4. Connection verification
    5. Success -> Save to disk
    6. Failure -> Recovery menu loop
    """
    console.print("\n--- GitMentor AI Setup Wizard ---")

    # Step 1: Select Deployment / Provider
    providers = list_providers()
    if not providers:
        console.print("[bold red]No AI providers available.[/bold red]")
        return {}

    cloud_providers = [p for p in providers if p.is_cloud]
    local_providers = [p for p in providers if not p.is_cloud]

    provider_choices = []
    if cloud_providers:
        for p in cloud_providers:
            provider_choices.append(f"Cloud: {p.display_name} ({p.id})")
    if local_providers:
        for p in local_providers:
            provider_choices.append(f"Local: {p.display_name} ({p.id})")

    selected_raw = questionary.select(
        "Select AI Provider:",
        choices=provider_choices
    ).ask()

    if not selected_raw:
        return {}

    # Extract provider_id
    provider_id = selected_raw.split("(")[-1].rstrip(")")
    provider = get_provider(provider_id)
    if not provider:
        console.print(f"[bold red]Unknown provider '{provider_id}'[/bold red]")
        return {}

    base_url = provider.default_base_url if not provider.is_cloud else ""

    # Step 2: Model Discovery & Selection
    model = _select_model(provider.id, api_key="", base_url=base_url)
    if not model:
        return {}

    # Step 3: Prompt for API Key (if cloud provider)
    api_key = ""
    if provider.is_cloud:
        api_key = questionary.password(f"Enter your {provider.display_name} API Key:").ask()
        if api_key is None:
            return {}

    # Step 4: Connection Verification & Recovery Loop
    return _verify_and_recover_loop(
        provider_id=provider.id,
        model=model,
        api_key=api_key or "",
        base_url=base_url
    )


def _select_model(provider_id: str, api_key: str = "", base_url: str = "") -> Optional[str]:
    """Fetch available models and present interactive selection menu."""
    console.print("\n⏳ Fetching available models...")

    discovered_models = list_models(provider_id, api_key=api_key, base_url=base_url)

    if discovered_models:
        choices = []
        for m in discovered_models:
            label = f"{m.id} (Recommended)" if m.recommended else m.id
            choices.append(label)
        choices.append("Manual entry")

        selected_model = questionary.select(
            "Select Model",
            choices=choices
        ).ask()

        if selected_model is None:
            return None

        if selected_model == "Manual entry":
            return questionary.text("Enter model name:").ask()

        # Clean off "(Recommended)" if present
        return selected_model.replace(" (Recommended)", "").strip()
    else:
        # Fall back to manual entry
        return questionary.text("Enter model name:").ask()


def _verify_and_recover_loop(
    provider_id: str,
    model: str,
    api_key: str,
    base_url: str = ""
) -> Dict[str, Any]:
    """Execute connection verification and handle recovery options on failure."""
    current_provider_id = provider_id
    current_model = model
    current_api_key = api_key
    current_base_url = base_url

    while True:
        provider = get_provider(current_provider_id)
        provider_display = provider.display_name if provider else current_provider_id

        console.print("\n⏳ Verifying connection...")
        result = verify_provider(
            provider=current_provider_id,
            model=current_model,
            api_key=current_api_key,
            base_url=current_base_url
        )

        if result.success:
            console.print("\n[bold green]✓ Connected successfully[/bold green]")
            console.print(f"[bold green]✓ Provider: {provider_display}[/bold green]")
            console.print(f"[bold green]✓ Model: {current_model}[/bold green]\n")
            console.print("Saving configuration...")

            config_data = {
                "ai_provider": current_provider_id,
                "ai_model": current_model,
                "api_key": current_api_key,
                "ai_base_url": current_base_url
            }

            save_config(config_data)
            console.print("[bold green]✓ Configuration saved successfully.[/bold green]")
            return config_data

        # Verification failed - DO NOT save anything
        console.print(f"\n[bold red]{result.message}[/bold red]\n")

        # Step 8: Recovery Options
        recovery_action = questionary.select(
            "Select Option:",
            choices=[
                "❯ Retry verification",
                "❯ Change API key",
                "❯ Change model",
                "❯ Change provider",
                "❯ Cancel"
            ]
        ).ask()

        if recovery_action is None or "Cancel" in recovery_action:
            console.print("\n[yellow]Configuration cancelled.[/yellow]")
            return {}

        if "Retry verification" in recovery_action:
            continue

        if "Change API key" in recovery_action:
            new_key = questionary.password(f"Enter your {provider_display} API Key:").ask()
            if new_key is not None:
                current_api_key = new_key
            continue

        if "Change model" in recovery_action:
            new_model = _select_model(current_provider_id, api_key=current_api_key, base_url=current_base_url)
            if new_model:
                current_model = new_model
            continue

        if "Change provider" in recovery_action:
            return run_setup_wizard()


def handle_interactive_config() -> None:
    """Manages switching, adding, and deleting LLM configurations via keyboard inputs."""
    config = load_config()

    current_provider = config.get("ai_provider")
    current_model = config.get("ai_model")

    if not current_provider or not current_model:
        console.print("\nNo LLM configured yet. Let's set one up!")
        run_setup_wizard()
        return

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
        run_setup_wizard()