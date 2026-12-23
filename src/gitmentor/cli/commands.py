import json
import typer
import git
from pathlib import Path
from rich.console import Console
from typing import Optional

from gitmentor.git.analyzer import (
    get_repo,
)
from gitmentor.git.snapshot import get_repository_snapshot
from gitmentor.diagnostics.engine import run_diagnostics
from gitmentor.cli.formatter import render_doctor_report, render_simulation_report
from gitmentor.cli import hooks
from gitmentor.safety import (
    DEFAULT_BACKUP_TTL_DAYS,
    execute_safe_command,
    list_backups,
    prune_backups,
    restore_backup,
    simulate_command as run_simulation,
)
from gitmentor.ai.handlers import (
    _handle_ask,
    _handle_why,
    _handle_explain,
    _handle_simulate,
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
            "state": report.state,
            "severity_counts": report.severity_counts,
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


@app.command(name="init")
def init_command(
    shell: str = typer.Argument("bash", help="Shell to generate the hook for (bash or zsh)"),
):
    """
    Print the opt-in shell hook that records failed git commands for `gitr why`.
    """
    try:
        snippet = hooks.generate_hook(shell)
    except ValueError as e:
        typer.secho(str(e), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)

    typer.echo(snippet)
    typer.secho(
        "\n# Add the snippet above to your shell rc file "
        f"(e.g. ~/.{shell.strip().lower()}rc) to enable failure capture.",
        fg=typer.colors.GREEN,
        err=True,
    )


@app.command(name="_record-failure", hidden=True)
def record_failure_command(
    command: str = typer.Option(..., "--command", help="The git command line that failed"),
    exit_code: int = typer.Option(..., "--exit-code", help="Exit code of the failed command"),
    cwd: str = typer.Option(..., "--cwd", help="Working directory the command ran in"),
    stderr_file: str = typer.Option(..., "--stderr-file", help="Temp file containing captured stderr"),
):
    """
    Internal: persist metadata for a failed git command (called by the shell hook).
    """
    try:
        stderr_text = Path(stderr_file).read_text(encoding="utf-8", errors="replace")
    except OSError:
        stderr_text = ""

    try:
        hooks.record_failure(
            command=command,
            exit_code=exit_code,
            cwd=cwd,
            stderr_text=stderr_text,
        )
    except OSError:
        pass  # recording must never break the shell
    raise typer.Exit(code=0)


@app.command(name="why")
def why_command(
    target_path: str = typer.Option(".", "--path", "-p", help="Path to target Git repository"),
    as_json: bool = typer.Option(False, "--json", "-j", help="Output explanation as JSON"),
    use_ai: bool = typer.Option(False, "--ai", help="Add LLM narration over the deterministic report"),
):
    """
    Explain active repository issues, risks, and why state operations are occurring.
    """
    _handle_why(target_path, as_json, use_ai)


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

@app.command(name="simulate")
def simulate_command(
    target_command: str = typer.Argument(..., help="The Git command you intend to run (e.g. 'git reset --hard HEAD~1')"),
    as_json: bool = typer.Option(False, "--json", "-j", help="Output deterministic simulation report as JSON"),
    use_ai: bool = typer.Option(False, "--ai", help="Add LLM narration over the deterministic simulation report"),
    target_path: str = typer.Option(".", "--path", "-p", help="Path to the target Git repository"),
):
    """
    Deterministically simulate an intended Git command's blast radius before executing it.
    """
    _handle_simulate(target_command, target_path=target_path, as_json=as_json, use_ai=use_ai)


@app.command(name="run")
def run_command(
    target_command: str = typer.Argument(..., help="The Git command to simulate, back up, and execute safely"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip interactive confirmation prompt"),
    as_json: bool = typer.Option(False, "--json", "-j", help="Output execution result as JSON"),
    target_path: str = typer.Option(".", "--path", "-p", help="Path to the target Git repository"),
):
    """
    Simulate blast radius, verify repository fingerprint (TOCTOU), create an expiring backup ref, and run a Git command safely.
    """
    try:
        report = run_simulation(target_path, target_command)
    except git.exc.InvalidGitRepositoryError:
        if as_json:
            print(json.dumps({"error": f"'{target_path}' is not a valid Git repository"}, indent=2))
        else:
            typer.secho(f"Error: '{target_path}' is not a valid Git repository.", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)
    except ValueError as exc:
        if as_json:
            print(json.dumps({"error": str(exc)}, indent=2))
        else:
            typer.secho(f"Error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)

    if not as_json:
        render_simulation_report(report)

    if not yes:
        if not typer.confirm("Proceed with executing this command?", default=False):
            if as_json:
                print(json.dumps({"executed": False, "aborted_reason": "user_cancelled"}, indent=2))
            else:
                console.print("[yellow]Aborted. No changes were made.[/yellow]")
            raise typer.Exit(code=1)

    result = execute_safe_command(target_path, target_command, simulation=report)

    if as_json:
        print(json.dumps(result.to_dict(), indent=2))
        if not result.executed or result.returncode != 0:
            raise typer.Exit(code=result.returncode or 1)
        return

    if not result.executed:
        console.print(f"[bold red]Aborted ({result.aborted_reason}):[/bold red] {result.stderr}")
        raise typer.Exit(code=result.returncode or 2)

    if result.stdout:
        typer.echo(result.stdout, nl=False)
    if result.stderr:
        typer.echo(result.stderr, err=True, nl=False)

    if result.backup and result.recovery_command:
        console.print(
            f"\n[bold green]Backup created:[/bold green] [cyan]{result.backup.ref}[/cyan]\n"
            f"[bold white]Undo with     :[/bold white] [bold cyan]{result.recovery_command}[/bold cyan]"
        )

    if result.returncode != 0:
        raise typer.Exit(code=result.returncode)


@app.command(name="undo")
def undo_command(
    backup_id: Optional[str] = typer.Argument(None, help="Backup ID to restore (shorthand for --apply <id>)"),
    list_flag: bool = typer.Option(False, "--list", "-l", help="List available backup refs and their ages"),
    apply_id: Optional[str] = typer.Option(None, "--apply", "-a", help="Restore repository to the specified backup ID"),
    prune: bool = typer.Option(False, "--prune", help="Delete expired backup refs"),
    ttl_days: float = typer.Option(DEFAULT_BACKUP_TTL_DAYS, "--ttl-days", help="Expiry threshold in days for --prune"),
    as_json: bool = typer.Option(False, "--json", "-j", help="Output result as JSON"),
    target_path: str = typer.Option(".", "--path", "-p", help="Path to the target Git repository"),
):
    """
    Inspect, restore, or prune expiring GitMentor backup refs (`refs/gitr/backup/*`).
    """
    target_id = apply_id or backup_id

    try:
        if prune:
            pruned = prune_backups(target_path, ttl_days=ttl_days)
            if as_json:
                print(json.dumps({"pruned": pruned, "count": len(pruned)}, indent=2))
            elif pruned:
                console.print(f"[bold green]Pruned {len(pruned)} expired backup(s):[/bold green]")
                for pid in pruned:
                    console.print(f"  - {pid}")
            else:
                console.print("[dim]No expired backups to prune.[/dim]")
            return

        if target_id:
            restored = restore_backup(target_path, target_id)
            if as_json:
                print(json.dumps({"restored": restored.to_dict()}, indent=2))
            else:
                console.print(
                    f"[bold green]Restored backup:[/bold green] [cyan]{restored.backup_id}[/cyan] "
                    f"(HEAD: {restored.head_oid[:8]})"
                )
            return

        # Default action (or --list): list backups
        records = list_backups(target_path)
        if as_json:
            print(json.dumps({"backups": [r.to_dict() for r in records]}, indent=2))
            return

        if not records:
            console.print("[dim]No GitMentor backups found in this repository.[/dim]")
            return

        console.print("\n[bold white]Available GitMentor Backups[/bold white]")
        for rec in records:
            extras = []
            if rec.has_worktree_backup:
                extras.append("worktree")
            if rec.has_untracked_backup:
                extras.append("untracked")
            extra_str = f" [{', '.join(extras)}]" if extras else ""
            console.print(
                f"  [cyan]{rec.backup_id}[/cyan]  HEAD={rec.head_oid[:8]}  "
                f"[dim]{rec.age_human}{extra_str}[/dim]"
            )
        console.print("\n[dim]Restore with: gitr undo --apply <backup-id>[/dim]\n")

    except git.exc.InvalidGitRepositoryError:
        if as_json:
            print(json.dumps({"error": f"'{target_path}' is not a valid Git repository"}, indent=2))
        else:
            typer.secho(f"Error: '{target_path}' is not a valid Git repository.", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)
    except (ValueError, RuntimeError) as exc:
        if as_json:
            print(json.dumps({"error": str(exc)}, indent=2))
        else:
            typer.secho(f"Error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)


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
    _handle_ask(target_command, comment, as_json, target_path)


@app.command(name="config")
def config_command(
    provider: Optional[str] = typer.Option(None, "--provider", "-p", help="AI Provider (e.g., ollama, openai, gemini, anthropic, openrouter)"),
    model: Optional[str] = typer.Option(None, "--model", "-m", help="Model name (e.g., llama3, gpt-4o, gemini-2.5-flash)"),
    api_key: Optional[str] = typer.Option(
        None,
        "--api-key",
        "-k",
        help=(
            "API Key. WARNING: passing it here leaks the key into your shell "
            "history and the process list — prefer `gitr config` (interactive "
            "prompt) or the GITMENTOR_API_KEY environment variable."
        ),
    ),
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


