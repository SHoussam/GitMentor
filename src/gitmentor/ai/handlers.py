import typer
from typing import Optional
from rich.console import Console
from rich.panel import Panel

from gitmentor.ai.prompt import build_ai_prompt
from gitmentor.ai.local import detect_local_models
from gitmentor.config.settings import load_config

# Make sure 'console' is instantiated with lowercase!
console = Console()


def show_ai_config_panel() -> None:
    """Displays a stylized panel guiding the developer to set up an AI model."""
    local_models = detect_local_models()

    if local_models:
        first_model = local_models[0]
        models_list = ", ".join(f"[bold cyan]{m}[/bold cyan]" for m in local_models)
        local_section = (
            f"[bold green]✔ Active Ollama Detected![/bold green] Found models: {models_list}\n"
            f"   [bold yellow]Quick Setup:[/bold yellow] [bold white]gitr config --provider ollama --model {first_model}[/bold white]\n"
        )
    else:
        local_section = (
            "[bold yellow]1. Local LLM (Ollama / LM Studio):[/bold yellow]\n"
            "   [bold white]gitr config --provider ollama --model llama3[/bold white]\n"
        )

    content = (
        "[bold red]✘ GitMentor AI is not configured.[/bold red]\n\n"
        "Normal diagnostic commands work anytime, but [bold cyan]'gitr run'[/bold cyan] and "
        "[bold cyan]'gitr ask'[/bold cyan] require an active AI model.\n\n"
        f"{local_section}\n"
        "[bold yellow]2. Cloud LLM (OpenAI, Gemini, Anthropic):[/bold yellow]\n"
        "   [bold white]gitr config --provider openai --model gpt-4o --api-key \"YOUR_KEY\"[/bold white]\n"
        "   [bold white]gitr config --provider gemini --model gemini-1.5-pro --api-key \"YOUR_KEY\"[/bold white]"
    )

    console.print(
        Panel(
            content,
            title="[bold magenta]🤖 GitMentor AI — Configuration Required[/bold magenta]",
            border_style="bright_blue",
            expand=False,
        )
    )


def _ensure_ai_configured() -> None:
    """Blocks execution if the AI provider is not properly configured."""
    config = load_config()
    provider = config.get("ai_provider", "").strip().lower()
    model = config.get("ai_model", "").strip()
    api_key = config.get("api_key", "").strip()

    # If completely unconfigured or missing provider/model
    if not provider or not model:
        show_ai_config_panel()
        raise typer.Exit(code=1)

    # If cloud provider selected without an API key
    cloud_providers = ["openai", "anthropic", "gemini"]
    if provider in cloud_providers and not api_key:
        console.print(f"[bold red]✘ API Key missing for cloud provider '{provider}'.[/bold red]")
        console.print(
            f"Run: [bold white]gitr config --provider {provider} --model {model} --api-key \"YOUR_KEY\"[/bold white]")
        raise typer.Exit(code=1)


def _handle_run_or_ask(
        target_command: str,
        comment: Optional[str] = None,
        as_json: bool = False,
        target_path: str = ".",
) -> None:
    """Core logic to prepare and display the AI prompt payload."""

    # Check gatekeeper before proceeding
    _ensure_ai_configured()

    payload = build_ai_prompt(
        target_command=target_command,
        comment=comment,
        target_path=target_path,
    )

    if as_json:
        console.print_json(data=payload)
        return

    repo_state = payload.get("repository_state", {})

    if "error" in repo_state:
        console.print(f"[bold red]Error:[/bold red] {repo_state['error']}")
        raise typer.Exit(code=1)

    repo_path = repo_state.get("repo_path", "Unknown Repository")
    current_branch = repo_state.get("branch", "HEAD")

    remote_rel = repo_state.get("remote_relationship", {})
    ahead = remote_rel.get("ahead", 0) if remote_rel else 0
    behind = remote_rel.get("behind", 0) if remote_rel else 0

    summary_header = (
        f"  [bold cyan]Intended Command :[/bold cyan] {target_command}\n"
        f"  [bold cyan]Developer Comment:[/bold cyan] {comment or 'N/A'}\n"
        f"  [bold cyan]Repository Path  :[/bold cyan] {repo_path}\n"
        f"  [bold cyan]Branch           :[/bold cyan] {current_branch} (Ahead: {ahead}, Behind: {behind})"
    )

    console.print(Panel(summary_header, title="[bold green]GitMentor AI — Analysis Payload[/bold green]", expand=False))

    console.print("\n[bold yellow]--- PREPARED AI PROMPT ---[/bold yellow]\n")
    console.print(payload["formatted_prompt"])
    console.print("\n" + "=" * 60)