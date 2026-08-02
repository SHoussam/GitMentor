import json
import typer
import git
from rich.console import Console
from typing import Optional
from gitmentor.git.analyzer import (
    get_repo,
    inspect_head_objects,
    get_reflog_entries,
    get_packfile_info,
    get_operation_states,
    get_diff_summary,
    get_ahead_behind,
)
from gitmentor.git.gitr import get_gitr_schema
from gitmentor.git.snapshot import get_repository_snapshot
from gitmentor.cli.formatter import render_doctor_report
from gitmentor.ai.prompt import build_ai_prompt
from gitmentor.ai.handlers import _handle_run_or_ask , show_ai_config_panel
from gitmentor.config.settings import load_config, save_config, CONFIG_FILE_PATH
from gitmentor.ai.configurator import handle_interactive_config
from gitmentor.llm import verify_provider, get_provider
console = Console()

app = typer.Typer(
    help="Git Mentor AI CLI - Terminal-first Git Intelligence Platform",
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


# -----------------------------------------------------------------------
# Doctor Command
# -----------------------------------------------------------------------

@app.command(name="doctor")
@app.command(name="dok")
def doctor_command(
    target_path: str = typer.Argument(".", help="Path to the target Git repository"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output diagnostic report as JSON"),
    reflog_count: int = typer.Option(5, "--reflog-count", "-c", help="Number of reflog entries to include"),
):
    """
    Inspect repository health and Git state (gm doctor).
    Renders human-readable report by default or JSON with --json.
    """
    try:
        snapshot = get_repository_snapshot(target_path, reflog_count=reflog_count)
        snapshot_dict = snapshot.to_dict()

        if json_output:
            print(json.dumps(snapshot_dict, indent=2))
        else:
            render_doctor_report(snapshot_dict)

    except git.exc.InvalidGitRepositoryError:
        if json_output:
            print(json.dumps({"error": f"'{target_path}' is not a valid Git repository"}, indent=2))
        else:
            typer.secho(f"Error: '{target_path}' is not a valid Git repository.", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)


# -----------------------------------------------------------------------
# Repository Snapshot Command
# -----------------------------------------------------------------------

@app.command(name="snapshot")
@app.command(name="all")
def snapshot_command(
    target_path: str = typer.Argument(".", help="Path to the target Git repository"),
):
    """
    Generate a complete, deduplicated JSON schema representing the repository state.
    """
    data = get_gitr_schema(target_path)
    print(json.dumps(data, indent=2))
    if "error" in data and data["error"]:
        raise typer.Exit(code=1)


# -----------------------------------------------------------------------
# Granular State Inspection Commands
# -----------------------------------------------------------------------

@app.command(name="objects")
def objects_command(
    target_path: str = typer.Argument(".", help="Path to the target Git repository")
):
    """Inspect current HEAD objects (commits, tree, blobs, tags)."""
    data = _handle_repo_error(inspect_head_objects, target_path)
    print(json.dumps(data, indent=2))


@app.command(name="reflog")
def reflog_command(
    target_path: str = typer.Argument(".", help="Path to the target Git repository"),
    count: int = typer.Option(5, "--count", "-c", help="Number of reflog entries to fetch"),
):
    """Retrieve recent Reflog entries for history and recovery exploration."""
    entries = _handle_repo_error(get_reflog_entries, target_path, max_entries=count)
    print(json.dumps({"reflog": entries}, indent=2))


@app.command(name="packfiles")
def packfiles_command(
    target_path: str = typer.Argument(".", help="Path to the target Git repository")
):
    """Inspect low-level disk footprint (packfile counts, loose objects, sizes)."""
    data = _handle_repo_error(get_packfile_info, target_path)
    print(json.dumps(data, indent=2))


@app.command(name="operations")
def operations_command(
    target_path: str = typer.Argument(".", help="Path to the target Git repository")
):
    """Check active state operations (Merge, Rebase, Cherry-Pick, Conflicts)."""
    data = _handle_repo_error(get_operation_states, target_path)
    print(json.dumps(data, indent=2))


@app.command(name="diffs")
def diffs_command(
    target_path: str = typer.Argument(".", help="Path to the target Git repository")
):
    """Get separated diff summaries for unstaged changes, staged files, and untracked files."""
    data = _handle_repo_error(get_diff_summary, target_path)
    print(json.dumps(data, indent=2))


@app.command(name="remote")
def remote_command(
    target_path: str = typer.Argument(".", help="Path to the target Git repository")
):
    """Calculate ahead/behind commit counts relative to tracking remote branch."""
    data = _handle_repo_error(get_ahead_behind, target_path)
    print(json.dumps(data, indent=2))


# -----------------------------------------------------------------------
# AI Advisory & Run Simulation Commands
# -----------------------------------------------------------------------

@app.command(name="run")
@app.command(name="ask")
def run_command(
    git_command: str = typer.Argument(..., help="The Git command you intend to run or get advice on (e.g. 'git push --force')"),
    comment: Optional[str] = typer.Option(None, "--comment", "-c", help="Optional comment or question about what you want to do"),
    target_path: str = typer.Option(".", "--path", "-p", help="Path to the target Git repository"),
    json_output: bool = typer.Option(False, "--json", "-j", help="Output prompt payload as JSON for LLM API integration"),
):
    """
    Simulate/analyze an intended Git command before executing it.
    Bundles the gitr all state, your command, and your notes into an AI prompt payload.
    """
    repo_state = get_gitr_schema(target_path)
    if "error" in repo_state and repo_state["error"]:
        typer.secho(f"Error: {repo_state['error']}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)

    ai_payload = build_ai_prompt(git_command, comment, repo_state)

    if json_output:
        print(json.dumps(ai_payload, indent=2))
    else:
        print("=" * 60)
        print("  GitMentor AI — Advisory Payload")
        print("=" * 60)
        print(f"  Intended Command : {ai_payload['intended_command']}")
        print(f"  Developer Note   : {ai_payload['user_comment'] or 'None'}")
        print(f"  Repository Path  : {ai_payload['repository_path']}")
        print(f"  Active Branch    : {ai_payload['branch']}")
        print("=" * 60)
        print()
        print(ai_payload["formatted_prompt"])
        print("=" * 60)
@app.command(name="run")
def run_command(
    target_command: str = typer.Argument(..., help="The Git command you intend to run (e.g. 'git push --force')"),
    comment: Optional[str] = typer.Option(None, "--comment", "-c", help="Developer comment or concern"),
    as_json: bool = typer.Option(False, "--json", "-j", help="Output raw JSON payload"),
    target_path: str = typer.Option(".", "--path", "-p", help="Path to the target Git repository"),
):
    """Analyze intent and generate an AI prompt payload."""
    _handle_run_or_ask(target_command, comment, as_json, target_path)

@app.command(name="ask")
def ask_command(
    target_command: str = typer.Argument(..., help="The Git command or question you intend to analyze"),
    comment: Optional[str] = typer.Option(None, "--comment", "-c", help="Developer comment or concern"),
    as_json: bool = typer.Option(False, "--json", "-j", help="Output raw JSON payload"),
    target_path: str = typer.Option(".", "--path", "-p", help="Path to the target Git repository"),
):
    """Alias for 'gitr run'."""
    _handle_run_or_ask(target_command, comment, as_json, target_path)


@app.command(name="config")
def config_command(
    provider: Optional[str] = typer.Option(None, "--provider", "-p", help="AI Provider (e.g., ollama, openai, gemini, anthropic, openrouter)"),
    model: Optional[str] = typer.Option(None, "--model", "-m", help="Model name (e.g., llama3, gpt-4o, gemini-2.5-flash)"),
    api_key: Optional[str] = typer.Option(None, "--api-key", "-k", help="API Key"),
    base_url: Optional[str] = typer.Option(None, "--base-url", "-b", help="Custom API Base URL"),
):
    """Configure AI provider, model, and API keys for GitMentor interactively or via flags."""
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

    # If no flags are passed, launch the interactive arrow-key configurator menu!
    handle_interactive_config()