"""Clean terminal formatter for Git Mentor AI diagnostic reports using Rich."""

import os
from typing import Dict, Any, Optional
from rich.console import Console
from rich.panel import Panel
from gitmentor.diagnostics.engine import DiagnosticReport, run_diagnostics
from gitmentor.diagnostics.checks import CheckStatus
from gitmentor.git.snapshot import RepositorySnapshot, get_repository_snapshot

console = Console()


def render_doctor_report(snapshot_dict: Dict[str, Any], report: Optional[DiagnosticReport] = None) -> None:
    """Renders a clean, color-coded Git Mentor diagnostic report to stdout without tables or emojis."""
    repo_path = snapshot_dict.get("repo_path", ".")
    repo_name = os.path.basename(repo_path) or repo_path
    branch = snapshot_dict.get("branch", "Unknown")

    ops = snapshot_dict.get("operations_state", {})
    merge_ip = ops.get("merge_in_progress", False)
    rebase_ip = ops.get("rebase_in_progress", False)
    cherry_ip = ops.get("cherry_pick_in_progress", False)
    conflicts = ops.get("conflicts", [])

    diffs = snapshot_dict.get("diffs", {})
    staged = diffs.get("staged_files", [])
    unstaged = diffs.get("unstaged_modified_files", [])
    untracked = diffs.get("untracked_files", [])

    remote = snapshot_dict.get("remote_relationship", {})
    tracking = remote.get("tracking_branch")
    ahead = remote.get("ahead", 0)
    behind = remote.get("behind", 0)

    # Compute diagnostic report if not provided
    if report is None:
        try:
            snapshot = get_repository_snapshot(repo_path)
            report = run_diagnostics(snapshot)
        except Exception:
            report = None

    state = report.state if report else "Unknown"
    counts = report.severity_counts if report else {level: 0 for level in ("critical", "high", "warning", "info")}

    # Color mapping for repository state
    state_colors = {
        "Clean": "bold green",
        "Modified": "bold blue",
        "Attention Needed": "bold yellow",
        "Blocked": "bold red",
    }
    state_color = state_colors.get(state, "bold white")

    severity_line = (
        f"[bold red]{counts['critical']} critical[/bold red] · "
        f"[bold orange3]{counts['high']} high[/bold orange3] · "
        f"[bold yellow]{counts['warning']} warning[/bold yellow] · "
        f"[bold cyan]{counts['info']} info[/bold cyan]"
    )

    # 1. Header & State Panel
    header_content = (
        f"[bold white]Repository  :[/bold white] [cyan]{repo_name}[/cyan] ({repo_path})\n"
        f"[bold white]Branch      :[/bold white] [cyan]{branch}[/cyan]\n"
        f"[bold white]State       :[/bold white] [{state_color}]{state}[/{state_color}]\n"
        f"[bold white]Findings    :[/bold white] {severity_line}"
    )

    console.print()
    console.print(Panel(header_content, title="[bold cyan]Git Mentor - Diagnostic Report[/bold cyan]", border_style="cyan", expand=False))

    # 2. Diagnostic Checks Section
    console.print("\n[bold white]Repository Checks[/bold white]")
    if report and report.checks:
        for check in report.checks:
            if check.status == CheckStatus.PASS:
                status_symbol = "[bold green]OK[/bold green]"
            elif check.status == CheckStatus.WARN:
                status_symbol = "[bold yellow]![/bold yellow]"
            else:
                status_symbol = "[bold red]X[/bold red]"

            console.print(f"  {status_symbol} {check.name}")
        console.print(f"\n  [bold cyan]{report.summary}[/bold cyan]")

    # 3. Working Tree Section
    console.print("\n[bold white]Working Tree[/bold white]")
    if not (staged or unstaged or untracked):
        console.print("  [green]Clean[/green]")
    else:
        if staged:
            console.print(f"  [bold yellow]Staged files ({len(staged)}):[/bold yellow]")
            for f in staged:
                console.print(f"    [green]+ {f}[/green]")
        if unstaged:
            console.print(f"  [bold yellow]Unstaged modified files ({len(unstaged)}):[/bold yellow]")
            for f in unstaged:
                console.print(f"    [yellow]M {f}[/yellow]")
        if untracked:
            console.print(f"  [bold yellow]Untracked files ({len(untracked)}):[/bold yellow]")
            for f in untracked:
                console.print(f"    [dim]? {f}[/dim]")

    # 4. Repository State & Remote Status
    console.print("\n[bold white]Repository State & Remote Status[/bold white]")
    if merge_ip:
        console.print("  [bold red]Merge in progress[/bold red]")
    if rebase_ip:
        console.print("  [bold red]Rebase in progress[/bold red]")
    if cherry_ip:
        console.print("  [bold red]Cherry-pick in progress[/bold red]")
    if conflicts:
        console.print(f"  [bold red]Conflicts ({len(conflicts)} unmerged files)[/bold red]")
        for c in conflicts:
            console.print(f"    [red]X {c}[/red]")

    if not (merge_ip or rebase_ip or cherry_ip or conflicts):
        console.print("  [green]No active state operations or conflicts[/green]")

    if tracking:
        console.print(f"  [bold white]Tracking Branch :[/bold white] [cyan]{tracking}[/cyan]")
        if ahead > 0 or behind > 0:
            console.print(f"  [bold white]Sync Status     :[/bold white] [yellow]Ahead: {ahead}, Behind: {behind}[/yellow]")
        else:
            console.print("  [bold white]Sync Status     :[/bold white] [green]Up to date[/green]")
    else:
        console.print("  [bold white]Tracking Branch :[/bold white] [yellow]None configured[/yellow]")

    # 5. Recommendations Section
    recs = report.recommendations if report else []
    next_steps = report.next_steps if report else []

    if recs or next_steps:
        console.print("\n[bold white]Recommendations[/bold white]")
        for rec in recs:
            console.print(f"  [bold yellow]Action:[/bold yellow] {rec}")

        if next_steps:
            console.print("\n[bold white]Next Commands[/bold white]")
            for step in next_steps:
                console.print(f"  [bold cyan]Run:[/bold cyan] {step}")
    else:
        console.print("\n[bold green]Repository is healthy and operating normally.[/bold green]")

    # 6. Execution Time
    if report and report.execution_time_ms is not None:
        console.print(f"\n[dim]Analysis completed in {report.execution_time_ms:.0f} ms[/dim]\n")


def render_simulation_report(report) -> None:
    """Renders a deterministic SimulationReport to stdout using Rich."""
    risk_colors = {
        "safe": "bold green",
        "low": "bold blue",
        "medium": "bold yellow",
        "high": "bold orange3",
        "critical": "bold red",
    }
    risk_color = risk_colors.get(report.risk_level, "bold white")
    short_fp = report.fingerprint.digest[:12]

    header = (
        f"[bold white]Command     :[/bold white] [cyan]{report.command}[/cyan]\n"
        f"[bold white]Risk Level  :[/bold white] [{risk_color}]{report.risk_level.upper()}[/{risk_color}]\n"
        f"[bold white]Destructive :[/bold white] {'Yes' if report.is_destructive else 'No'}\n"
        f"[bold white]Fingerprint :[/bold white] [dim]{short_fp}[/dim] (HEAD: {report.fingerprint.head_oid[:8]})\n"
        f"[bold white]Summary     :[/bold white] {report.summary}"
    )

    console.print()
    console.print(
        Panel(
            header,
            title="[bold cyan]Git Mentor - Blast-Radius Simulation[/bold cyan]",
            border_style="red" if report.risk_level in ("critical", "high") else "cyan",
            expand=False,
        )
    )

    if report.predicted_losses:
        console.print(
            f"\n[bold white]Predicted Losses ({len(report.predicted_losses)})[/bold white] "
            f"[dim]({report.irreversible_count} irreversible · "
            f"{report.reflog_recoverable_count} recoverable via reflog)[/dim]"
        )
        for loss in report.predicted_losses:
            tag = (
                "[bold red]IRREVERSIBLE[/bold red]"
                if loss.recovery == "irreversible"
                else "[bold yellow]REFLOG[/bold yellow]"
            )
            detail = f" — {loss.detail}" if loss.detail else ""
            console.print(f"  {tag} \\[{loss.kind}] [cyan]{loss.target}[/cyan]{detail}")
    else:
        console.print("\n[bold green]No data loss predicted.[/bold green]")

    if report.affected_refs:
        console.print("\n[bold white]Affected Refs[/bold white]")
        for ref in report.affected_refs:
            console.print(f"  [cyan]{ref}[/cyan]")

    if report.warnings:
        console.print("\n[bold yellow]Warnings[/bold yellow]")
        for warn in report.warnings:
            console.print(f"  [yellow]! {warn}[/yellow]")

    if report.notes:
        console.print("\n[bold white]Notes[/bold white]")
        for note in report.notes:
            console.print(f"  [dim]{note}[/dim]")

    if report.safer_alternatives:
        console.print("\n[bold white]Safer Alternatives[/bold white]")
        for alt in report.safer_alternatives:
            console.print(f"  [green]{alt}[/green]")
    console.print()
