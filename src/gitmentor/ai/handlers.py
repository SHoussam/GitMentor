import json
import typer
from typing import Optional
from rich.console import Console
from rich.panel import Panel

from gitmentor.ai.prompt import build_ai_prompt
from gitmentor.ai.local import detect_local_models
from gitmentor.config.settings import load_config
from gitmentor.git.snapshot import get_repository_snapshot
from gitmentor.diagnostics.engine import run_diagnostics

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
        "Normal diagnostic commands work anytime, but AI features require an active AI model.\n\n"
        f"{local_section}\n"
        "[bold yellow]2. Cloud LLM (OpenAI, Gemini, Anthropic):[/bold yellow]\n"
        "   [bold white]gitr config --provider openai --model gpt-4o --api-key \"YOUR_KEY\"[/bold white]\n"
        "   [bold white]gitr config --provider gemini --model gemini-2.5-flash --api-key \"YOUR_KEY\"[/bold white]"
    )

    console.print(
        Panel(
            content,
            title="[bold cyan]GitMentor AI - Configuration Required[/bold cyan]",
            border_style="cyan",
            expand=False,
        )
    )


def is_ai_configured() -> bool:
    """Checks if an AI provider and model are properly configured."""
    config = load_config()
    provider = config.get("ai_provider", "").strip().lower()
    model = config.get("ai_model", "").strip()
    api_key = config.get("api_key", "").strip()

    if not provider or not model:
        return False

    cloud_providers = ["openai", "anthropic", "gemini"]
    if provider in cloud_providers and not api_key:
        return False

    return True


def _ensure_ai_configured() -> None:
    """Blocks execution if the AI provider is not properly configured."""
    if not is_ai_configured():
        show_ai_config_panel()
        raise typer.Exit(code=1)


def _handle_run_or_ask(
        target_command: str,
        comment: Optional[str] = None,
        as_json: bool = False,
        target_path: str = ".",
) -> None:
    """Core logic to prepare and display the AI prompt payload for simulation or questions."""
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
    if "error" in repo_state and isinstance(repo_state["error"], str):
        console.print(f"[bold red]Error:[/bold red] {repo_state['error']}")
        raise typer.Exit(code=1)

    repo_path = repo_state.get("repo_path", "Unknown Repository")
    current_branch = repo_state.get("branch", "HEAD")

    remote_rel = repo_state.get("remote_relationship", {})
    ahead = remote_rel.get("ahead", 0) if remote_rel else 0
    behind = remote_rel.get("behind", 0) if remote_rel else 0

    summary_header = (
        f"  [bold white]Intended Command :[/bold white] [cyan]{target_command}[/cyan]\n"
        f"  [bold white]Developer Comment:[/bold white] {comment or 'N/A'}\n"
        f"  [bold white]Repository Path  :[/bold white] {repo_path}\n"
        f"  [bold white]Branch           :[/bold white] [cyan]{current_branch}[/cyan] (Ahead: {ahead}, Behind: {behind})"
    )

    console.print(Panel(summary_header, title="[bold cyan]GitMentor AI - Analysis Payload[/bold cyan]", border_style="cyan", expand=False))
    console.print("\n[bold yellow]PREPARED AI PROMPT[/bold yellow]\n")
    console.print(payload["formatted_prompt"])
    console.print("\n" + "=" * 60)


def _handle_why(target_path: str = ".", as_json: bool = False) -> None:
    """Analyzes active repository issues and provides a clear explanation of 'why' they occurred."""
    snapshot = get_repository_snapshot(target_path)
    report = run_diagnostics(snapshot)

    if as_json:
        console.print_json(data=report.to_dict())
        return

    console.print()
    console.print(Panel(
        f"[bold white]Repository State Explanation[/bold white]\n"
        f"Health Score : [bold cyan]{report.health_score}/100[/bold cyan] ({report.risk_level} Risk)\n"
        f"Summary      : {report.summary}",
        title="[bold cyan]GitMentor AI - Why Report[/bold cyan]",
        border_style="cyan",
        expand=False,
    ))

    if not report.diagnostics:
        console.print("\n[bold green]No active issues detected in the repository.[/bold green]")
        console.print("Your working directory is clean and in a healthy state.")
        return

    console.print("\n[bold white]Active Issues & Diagnostic Explanations[/bold white]\n")
    for diag in report.diagnostics:
        console.print(f"[bold yellow]Issue Code   :[/bold yellow] [bold white]{diag.code}[/bold white]")
        console.print(f"[bold yellow]Severity     :[/bold yellow] {diag.severity.upper()}")
        console.print(f"[bold yellow]Explanation  :[/bold yellow] {diag.message}")
        if diag.recommendation:
            console.print(f"[bold yellow]Fix Action   :[/bold yellow] {diag.recommendation}")
        if diag.next_step:
            console.print(f"[bold yellow]Next Command :[/bold yellow] [cyan]{diag.next_step}[/cyan]")
        console.print("-" * 50)


def _handle_explain(git_command: str, target_path: str = ".", as_json: bool = False) -> None:
    """Teaches a Git command concept and explains its impact on the repository."""
    snapshot = get_repository_snapshot(target_path)
    payload = build_ai_prompt(
        target_command=f"explain {git_command}",
        comment=f"Explain what '{git_command}' does and how it affects branch '{snapshot.branch}'",
        target_path=target_path,
    )

    if as_json:
        console.print_json(data=payload)
        return

    console.print()
    content = (
        f"[bold white]Target Command:[/bold white] [cyan]{git_command}[/cyan]\n"
        f"[bold white]Current Branch:[/bold white] [cyan]{snapshot.branch}[/cyan]\n\n"
        f"[bold yellow]Command Explanation & Concept:[/bold yellow]\n"
        f"Running [cyan]'{git_command}'[/cyan] will evaluate the commit history relative to your branch.\n"
        f"Always verify clean working state using [cyan]'gitr doctor'[/cyan] before performing history-modifying actions."
    )
    console.print(Panel(content, title=f"[bold cyan]GitMentor - Command Explanation[/bold cyan]", border_style="cyan", expand=False))