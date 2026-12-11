import json
import typer
from typing import Any, Dict, List, Optional
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel

from gitmentor.ai.prompt import build_projected_context
from gitmentor.ai.local import detect_local_models
from gitmentor.config.settings import load_config
from gitmentor.git.snapshot import get_repository_snapshot
from gitmentor.diagnostics.engine import run_diagnostics
from gitmentor.llm import get_provider, list_providers

console = Console()


def show_ai_config_panel() -> None:
    """Displays a stylized panel guiding the developer to set up an AI model."""
    # detect_local_models() returns Dict[str, List[str]]; only keep providers
    # that actually have models available.
    local_models = {
        provider: models
        for provider, models in detect_local_models().items()
        if models
    }

    if local_models:
        provider_name, models = next(iter(local_models.items()))
        first_model = models[0]
        models_list = ", ".join(f"[bold cyan]{m}[/bold cyan]" for m in models)
        provider_id = provider_name.lower().replace(" ", "")
        local_section = (
            f"[bold green]✔ Active {provider_name} Detected![/bold green] Found models: {models_list}\n"
            f"   [bold yellow]Quick Setup:[/bold yellow] [bold white]gitr config --provider {provider_id} --model {first_model}[/bold white]\n"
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


def _ai_credentials() -> tuple:
    """Returns (provider_id, model, api_key, base_url) from the user config."""
    config = load_config()
    return (
        (config.get("ai_provider") or "").strip(),
        (config.get("ai_model") or "").strip(),
        (config.get("api_key") or "").strip(),
        (config.get("ai_base_url") or "").strip(),
    )


def generate_ai_response(payload: Dict[str, Any]) -> str:
    """Send a projected context payload to the configured provider.

    Wraps ``BaseProvider.generate()`` (see ``gitmentor.llm.registry``) and
    converts missing configuration, unknown providers, and network/provider
    exceptions into actionable terminal messages.
    """
    _ensure_ai_configured()
    provider_id, model, api_key, base_url = _ai_credentials()

    provider = get_provider(provider_id)
    if provider is None:
        available = ", ".join(sorted(p.id for p in list_providers())) or "none"
        console.print(
            f"[bold red]Error:[/bold red] Unknown AI provider "
            f"'[bold white]{provider_id}[/bold white]'."
        )
        console.print(
            f"[dim]Available providers: {available}. "
            "Re-run `gitr config --provider <id> --model <model>`.[/dim]"
        )
        raise typer.Exit(code=1)

    try:
        return provider.generate(
            payload["formatted_prompt"],
            model=model,
            api_key=api_key,
            base_url=base_url,
        )
    except Exception as exc:
        console.print(f"[bold red]AI request failed:[/bold red] {exc}")
        console.print(
            "[dim]Check network access, your API key, and the model name "
            "with `gitr config`.[/dim]"
        )
        raise typer.Exit(code=1)


def _print_narration(text: str, title: str) -> None:
    """Renders an LLM response as Rich Markdown inside a panel."""
    console.print()
    console.print(
        Panel(
            Markdown(text),
            title=f"[bold cyan]{title}[/bold cyan]",
            border_style="cyan",
            expand=False,
        )
    )


def _handle_ask(
        target_command: str,
        comment: Optional[str] = None,
        as_json: bool = False,
        target_path: str = ".",
) -> None:
    """Sends the field-projected context to the configured LLM and renders its answer."""
    payload = build_projected_context("ask", target_command, comment, target_path)

    if payload.get("error"):
        if as_json:
            print(json.dumps({"error": payload["error"]}, indent=2))
        else:
            console.print(f"[bold red]Error:[/bold red] {payload['error']}")
        raise typer.Exit(code=1)

    response = generate_ai_response(payload)

    if as_json:
        print(json.dumps({**payload, "ai_response": response}, indent=2, default=str))
        return

    facts = payload["repository_facts"]
    remote = facts.get("remote_relationship") or {}
    summary_header = (
        f"  [bold white]Question   :[/bold white] {target_command}\n"
        f"  [bold white]Comment    :[/bold white] {comment or 'N/A'}\n"
        f"  [bold white]Repository :[/bold white] {facts.get('repo_path', 'Unknown')}\n"
        f"  [bold white]Branch     :[/bold white] [cyan]{facts.get('branch', 'HEAD')}[/cyan] "
        f"(Ahead: {remote.get('ahead', 0)}, Behind: {remote.get('behind', 0)})"
    )
    console.print(
        Panel(
            summary_header,
            title="[bold cyan]GitMentor AI - Ask[/bold cyan]",
            border_style="cyan",
            expand=False,
        )
    )
    console.print(Markdown(response))


def _handle_why(target_path: str = ".", as_json: bool = False, use_ai: bool = False) -> None:
    """Analyzes the last captured git failure (if any) plus active repository issues."""
    snapshot = get_repository_snapshot(target_path)
    report = run_diagnostics(snapshot)

    # Load the last failure captured by the opt-in shell hook (if any) and
    # match it against the deterministic rule table.
    from gitmentor.cli import hooks
    from gitmentor.diagnostics import error_rules

    last_error = hooks.load_last_error(repo=snapshot.repo_path)
    if last_error is not None:
        failure = error_rules.explain_failure(
            last_error.get("stderr", ""), snapshot
        )
        failure["command"] = last_error.get("command")
        failure["exit_code"] = last_error.get("exit_code")
        failure["timestamp"] = last_error.get("timestamp")
    else:
        failure = None

    # Optional LLM narration: deterministic output stays the default and works
    # offline; `--ai` adds a plain-English summary over the verified facts.
    ai_narration = None
    if use_ai:
        ai_payload = build_projected_context(
            "why",
            "gitr why",
            None,
            target_path,
            snapshot=snapshot,
            report=report,
            last_failure=failure,
        )
        ai_narration = generate_ai_response(ai_payload)

    if as_json:
        payload = report.to_dict()
        payload["last_failure"] = failure
        if use_ai:
            payload["ai_narration"] = ai_narration
        console.print_json(data=payload)
        return

    console.print()
    console.print(Panel(
        f"[bold white]Repository State Explanation[/bold white]\n"
        f"State       : [bold cyan]{report.state}[/bold cyan]\n"
        f"Findings    : {report.severity_counts.get('critical', 0)} critical, "
        f"{report.severity_counts.get('high', 0)} high, "
        f"{report.severity_counts.get('warning', 0)} warning, "
        f"{report.severity_counts.get('info', 0)} info\n"
        f"Summary     : {report.summary}",
        title="[bold cyan]GitMentor AI - Why Report[/bold cyan]",
        border_style="cyan",
        expand=False,
    ))

    # --- Last captured failure (from the opt-in shell hook) ---
    if failure is not None:
        console.print("\n[bold white]Last Captured Git Failure[/bold white]\n")
        console.print(f"[bold yellow]Command   :[/bold yellow] [cyan]{failure['command']}[/cyan]")
        console.print(f"[bold yellow]Exit Code :[/bold yellow] {failure['exit_code']}")
        if failure.get("timestamp"):
            console.print(f"[bold yellow]When      :[/bold yellow] {failure['timestamp']}")

        if failure["matched"]:
            rule = failure["rule"]
            console.print(f"[bold yellow]Diagnosis :[/bold yellow] [bold white]{rule['title']}[/bold white]")
            console.print(f"[bold yellow]Why       :[/bold yellow] {rule['explanation']}")
            console.print(f"[bold yellow]Fix       :[/bold yellow] {rule['fix']}")
            if rule.get("next_step"):
                console.print(f"[bold yellow]Next      :[/bold yellow] [cyan]{rule['next_step']}[/cyan]")
        else:
            console.print("[bold yellow]Diagnosis :[/bold yellow] No known rule matched this error.")
            console.print("[bold yellow]Raw stderr:[/bold yellow]")
            for line in (failure.get("stderr") or "").strip().splitlines()[:8]:
                console.print(f"  [dim]{line}[/dim]")
        console.print("-" * 50)

    if not report.diagnostics:
        console.print("\n[bold green]No active issues detected in the repository.[/bold green]")
        console.print("Your working directory is clean and in a healthy state.")
    else:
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

    if ai_narration is not None:
        _print_narration(ai_narration, title="GitMentor AI - Why Narration")


# Offline fallback for `gitr explain` when no AI provider is configured:
# concept text keyed on the command's leading verb (after an optional `git`).
_COMMAND_CONCEPTS: Dict[str, str] = {
    "pull": "Fetches remote updates and integrates them into your current branch (merge by default; `--rebase` replays your commits on top).",
    "fetch": "Downloads remote commits and refs without touching your branch or working tree.",
    "push": "Publishes local commits to the remote branch; rejected when the remote has commits you do not.",
    "rebase": "Replays your local commits on top of a new base, rewriting commit hashes and history.",
    "merge": "Joins another branch's history into the current branch with a merge commit (or a fast-forward).",
    "reset": "Moves the current branch pointer; `--hard` also overwrites tracked working-tree files.",
    "checkout": "Switches branches, or restores working-tree files when paths are given (`--` discards local edits).",
    "switch": "Switches branches — the dedicated, safer alternative to `checkout`.",
    "restore": "Restores working-tree or index files from a given source.",
    "clean": "Deletes untracked files; requires `-f` and cannot be undone.",
    "stash": "Parks uncommitted changes on a side stack so you can return to them later.",
    "commit": "Records staged changes as a new commit on the current branch.",
    "add": "Stages file changes for the next commit.",
    "branch": "Creates, renames, or deletes branch pointers — no history is touched.",
    "tag": "Creates or moves a named reference, usually pointing at a commit.",
    "cherry-pick": "Applies the changes from specific commits onto the current branch as new commits.",
    "revert": "Creates new commits that undo earlier ones — safe for already-published history.",
    "init": "Creates a new empty repository in the target directory.",
    "clone": "Copies a remote repository, including history, into a new directory.",
    "reflog": "Shows the local history of HEAD movements — the safety net for recovering 'lost' commits.",
    "status": "Shows staged, unstaged, and untracked changes.",
    "log": "Shows commit history for the current branch.",
    "diff": "Shows unstaged (or staged, with `--staged`) changes between files and the index/HEAD.",
}

_DESTRUCTIVE_MARKERS: Dict[str, str] = {
    "--hard": "`reset --hard` / `checkout --` overwrite tracked files that are not in the index or a commit.",
    "--force": "Forced updates can overwrite remote refs other people rely on.",
    "-f": "Forced cleanup (`clean -f`) deletes untracked files permanently.",
    "-fd": "Forced cleanup (`clean -fd`) deletes untracked files and directories permanently.",
    "--amend": "`commit --amend` rewrites the last commit's hash.",
}


def _deterministic_explanation(git_command: str, facts: Dict[str, Any]) -> List[str]:
    """Builds an offline, repo-grounded explanation from projected facts only."""
    tokens = git_command.split()
    verb = tokens[0] if tokens else ""
    if verb == "git" and len(tokens) > 1:
        verb = tokens[1]
    concept = _COMMAND_CONCEPTS.get(
        verb,
        f"Runs the Git subcommand '{verb}' — see `git help {verb}` for the full reference.",
    )

    lines = [
        f"  [bold yellow]Concept :[/bold yellow] {concept}",
        f"  [bold yellow]Context :[/bold yellow] branch "
        f"[cyan]{facts.get('branch', 'HEAD')}[/cyan] is "
        f"{'clean' if facts.get('working_tree_clean') else 'modified'} "
        f"in {facts.get('repo_path', 'this repository')}",
    ]

    remote = facts.get("remote_relationship") or {}
    tracking = remote.get("tracking_branch")
    if tracking:
        lines.append(
            f"  [bold yellow]Remote  :[/bold yellow] ahead {remote.get('ahead', 0)} / "
            f"behind {remote.get('behind', 0)} vs [cyan]{tracking}[/cyan]"
        )

    operations = facts.get("operations_state") or {}
    active = [
        name.replace("_in_progress", "").replace("_", " ")
        for name in ("merge_in_progress", "rebase_in_progress", "cherry_pick_in_progress")
        if operations.get(name)
    ]
    conflicts = operations.get("conflicts") or []
    if active:
        lines.append(
            f"  [bold red]Warning :[/bold red] a {' / '.join(active)} is already in progress"
        )
    if conflicts:
        lines.append(
            f"  [bold red]Conflicts:[/bold red] {len(conflicts)} path(s) unresolved"
        )

    for marker, warning in _DESTRUCTIVE_MARKERS.items():
        if marker in tokens:
            lines.append(f"  [bold red]Risk    :[/bold red] {warning}")
            break

    lines.append(
        "  [bold yellow]Verify  :[/bold yellow] run [cyan]gitr doctor[/cyan] before "
        "history-modifying actions"
    )
    return lines


def _handle_explain(git_command: str, target_path: str = ".", as_json: bool = False) -> None:
    """Explains a Git command grounded in projected repo state (LLM narration when configured)."""
    payload = build_projected_context(
        "explain",
        git_command,
        comment=f"Explain what '{git_command}' does and how it affects the current repository state",
        target_path=target_path,
    )

    error = payload.get("error")
    if error:
        if as_json:
            print(json.dumps({"error": error}, indent=2))
        else:
            console.print(f"[bold red]Error:[/bold red] {error}")
        raise typer.Exit(code=1)

    # LLM narration when a provider is configured; otherwise fall back to an
    # offline explanation built from the same projected facts.
    ai_response = generate_ai_response(payload) if is_ai_configured() else None

    if as_json:
        print(json.dumps({**payload, "ai_response": ai_response}, indent=2, default=str))
        return

    facts = payload["repository_facts"]
    remote = facts.get("remote_relationship") or {}
    header = (
        f"  [bold white]Target Command :[/bold white] [cyan]{git_command}[/cyan]\n"
        f"  [bold white]Current Branch :[/bold white] [cyan]{facts.get('branch', 'HEAD')}[/cyan]\n"
        f"  [bold white]Working Tree   :[/bold white] "
        f"{'clean' if facts.get('working_tree_clean') else 'modified'}\n"
        f"  [bold white]Ahead / Behind :[/bold white] "
        f"{remote.get('ahead', 0)} / {remote.get('behind', 0)}"
    )
    console.print(
        Panel(
            header,
            title="[bold cyan]GitMentor - Command Explanation[/bold cyan]",
            border_style="cyan",
            expand=False,
        )
    )

    if ai_response is not None:
        console.print(Markdown(ai_response))
    else:
        for line in _deterministic_explanation(git_command, facts):
            console.print(line)
        console.print(
            "\n[dim]Tip: run `gitr config` to enable AI narrated explanations.[/dim]"
        )


def _handle_simulate(
    target_command: str,
    target_path: str = ".",
    as_json: bool = False,
    use_ai: bool = False,
) -> None:
    """Runs the deterministic blast-radius simulator without requiring LLM config."""
    import git
    from gitmentor.safety.simulator import simulate_command
    from gitmentor.cli.formatter import render_simulation_report

    try:
        report = simulate_command(target_path, target_command)
    except git.exc.InvalidGitRepositoryError:
        if as_json:
            print(json.dumps({"error": f"'{target_path}' is not a valid Git repository"}, indent=2))
        else:
            typer.secho(
                f"Error: '{target_path}' is not a valid Git repository.",
                fg=typer.colors.RED,
                err=True,
            )
        raise typer.Exit(code=1)
    except ValueError as exc:
        if as_json:
            print(json.dumps({"error": str(exc)}, indent=2))
        else:
            typer.secho(f"Error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)

    # Deterministic simulation stays the default; `--ai` narrates the verified
    # SimulationReport facts through the configured provider.
    ai_narration = None
    if use_ai:
        ai_payload = build_projected_context(
            "simulate",
            target_command,
            None,
            target_path,
            simulation=report.to_dict(),
            include_diagnostics=False,
        )
        ai_narration = generate_ai_response(ai_payload)

    if as_json:
        data = report.to_dict()
        if use_ai:
            data["ai_narration"] = ai_narration
        print(json.dumps(data, indent=2))
        return

    render_simulation_report(report)

    if ai_narration is not None:
        _print_narration(ai_narration, title="GitMentor AI - Simulation Narration")