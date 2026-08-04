import json
import typer
import git
from rich.console import Console
from typing import Optional

from gitmentor.git.analyzer import (
    get_repo,
)
from gitmentor.git.snapshot import get_repository_snapshot
from gitmentor.diagnostics.engine import run_diagnostics
from gitmentor.cli.formatter import render_doctor_report
from gitmentor.ai.handlers import (
    _handle_run_or_ask,
    _handle_why,
    _handle_explain,
)
from gitmentor.ai.configurator import handle_interactive_config
from gitmentor.config.settings import load_config, save_config
from gitmentor.llm import verify_provider, get_provider

console = Console()

app = typer.Typer(
    help="Git Mentor AI - Terminal-first Git Intelligence Platform",
    no_args_is_help=True,
)


def _handle_repo_error(func, target_path: str, *args, **kwargs):
    """Utility wrapper to catch InvalidGitRepositoryError safely across commands."""
    try:
        repo = get_repo(target_path)
        return func(repo, *args, **kwargs)
    except git.exc.InvalidGitRepositoryError:
        typer.secho(f"Error: '{target_path}' is not a valid Git repository.", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)
    except Exception as e:
        typer.secho(f"Error: {e}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)


# =======================================================================
# Public Intention-Based Commands
# =======================================================================
@app.command("doc", hidden=True)
@app.command(name="doctor")
def doctor_command(
    target_path: str = typer.Argument(".", help="Path to the target Git repository"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output diagnostic report as JSON"),
    reflog_count: int = typer.Option(5, "--reflog-count", "-c", help="Number of reflog entries to include"),
):
    """
    [doc] Inspect repository health and Git state with diagnostic checks and health score .
    """
    try:
        snapshot = get_repository_snapshot(target_path, reflog_count=reflog_count)
        report = run_diagnostics(snapshot)
        snapshot_dict = snapshot.to_dict()

        # Enrich snapshot dict with structured diagnostics and report findings
        snapshot_dict.update({
            "health_score": report.health_score,
            "risk_level": report.risk_level,
            "diagnostics": [d.to_dict() for d in report.diagnostics],
            "checks": [c.to_dict() for c in report.checks],
            "recommendations": report.recommendations,
            "next_steps": report.next_steps,
            "execution_time_ms": report.execution_time_ms,
            "summary": report.summary,
        })

        if json_output:
            print(json.dumps(snapshot_dict, indent=2))
        else:
            render_doctor_report(snapshot_dict, report)

    except git.exc.InvalidGitRepositoryError:
        if json_output:
            print(json.dumps({"error": f"'{target_path}' is not a valid Git repository"}, indent=2))
        else:
            typer.secho(f"Error: '{target_path}' is not a valid Git repository.", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)


@app.command(name="why")
def why_command(
    target_path: str = typer.Option(".", "--path", "-p", help="Path to target Git repository"),
    as_json: bool = typer.Option(False, "--json", "-j", help="Output explanation as JSON"),
):
    """
    Explain active repository issues, risks, and why state operations are occurring.
    """
    _handle_why(target_path, as_json)


@app.command(name="explain")
def explain_command(
    git_command: str = typer.Argument(..., help="The Git command to explain (e.g. 'git pull --rebase')"),
    target_path: str = typer.Option(".", "--path", "-p", help="Path to target Git repository"),
    as_json: bool = typer.Option(False, "--json", "-j", help="Output explanation prompt as JSON"),
):
    """
    Teaches underlying Git concepts and explains command behavior relative to your repository state.
    """
    _handle_explain(git_command, target_path, as_json)

@app.command(name="run", hidden=True)
@app.command(name="simulate")
def simulate_command(
    target_command: str = typer.Argument(..., help="The Git command you intend to run (e.g. 'git pull --rebase')"),
    comment: Optional[str] = typer.Option(None, "--comment", "-c", help="Developer comment or concern"),
    as_json: bool = typer.Option(False, "--json", "-j", help="Output raw JSON payload"),
    target_path: str = typer.Option(".", "--path", "-p", help="Path to the target Git repository"),
):
    """
    [run] Simulate and analyze an intended Git command before executing it.
    """
    _handle_run_or_ask(target_command, comment, as_json, target_path)



@app.command(name="ask")
def ask_command(
    target_command: str = typer.Argument(..., help="The Git command or question you intend to analyze"),
    comment: Optional[str] = typer.Option(None, "--comment", "-c", help="Developer comment or concern"),
    as_json: bool = typer.Option(False, "--json", "-j", help="Output raw JSON payload"),
    target_path: str = typer.Option(".", "--path", "-p", help="Path to the target Git repository"),
):
    """
    Ask Git Mentor AI for advice or guidance on Git operations.
    """
    _handle_run_or_ask(target_command, comment, as_json, target_path)


@app.command(name="config")
def config_command(
    provider: Optional[str] = typer.Option(None, "--provider", "-p", help="AI Provider (e.g., ollama, openai, gemini, anthropic, openrouter)"),
    model: Optional[str] = typer.Option(None, "--model", "-m", help="Model name (e.g., llama3, gpt-4o, gemini-2.5-flash)"),
    api_key: Optional[str] = typer.Option(None, "--api-key", "-k", help="API Key"),
    base_url: Optional[str] = typer.Option(None, "--base-url", "-b", help="Custom API Base URL"),
):
    """
    Configure AI provider, model, and API keys for GitMentor interactively or via flags.
    """
    if any([provider, model, api_key is not None, base_url is not None]):
        config = load_config()
        target_provider = (provider or config.get("ai_provider", "")).strip()
        target_model = (model or config.get("ai_model", "")).strip()
        target_api_key = (api_key if api_key is not None else config.get("api_key", "")).strip()
        target_base_url = (base_url if base_url is not None else config.get("ai_base_url", "")).strip()

        if not target_provider:
            console.print("[bold red]Error: Provider must be specified.[/bold red]")
            raise typer.Exit(code=1)
        if not target_model:
            console.print("[bold red]Error: Model must be specified.[/bold red]")
            raise typer.Exit(code=1)

        console.print("\n⏳ Verifying connection...")
        result = verify_provider(
            provider=target_provider,
            model=target_model,
            api_key=target_api_key,
            base_url=target_base_url,
        )

        if not result.success:
            console.print(f"\n[bold red]{result.message}[/bold red]")
            raise typer.Exit(code=1)

        provider_inst = get_provider(target_provider)
        provider_display = provider_inst.display_name if provider_inst else target_provider

        console.print("\n[bold green]✓ Connected successfully[/bold green]")
        console.print(f"[bold green]✓ Provider: {provider_display}[/bold green]")
        console.print(f"[bold green]✓ Model: {target_model}[/bold green]\n")
        console.print("Saving configuration...")

        new_config = {
            "ai_provider": target_provider,
            "ai_model": target_model,
            "api_key": target_api_key,
            "ai_base_url": target_base_url,
        }
        save_config(new_config)
        console.print("[bold green]✓ Configuration saved successfully.[/bold green]")
        return

    handle_interactive_config()


