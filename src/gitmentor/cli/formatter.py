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

    score = report.health_score if report else 100
    risk = report.risk_level if report else "Low"

    # Color mapping for Health Score and Risk Level
    if score >= 90:
        score_color = "bold green"
    elif score >= 70:
        score_color = "bold yellow"
    elif score >= 40:
        score_color = "bold orange3"
    else:
        score_color = "bold red"

    # 1. Header & Health Score Panel
    header_content = (
        f"[bold white]Repository  :[/bold white] [cyan]{repo_name}[/cyan] ({repo_path})\n"
        f"[bold white]Branch      :[/bold white] [cyan]{branch}[/cyan]\n"
        f"[bold white]Health Score:[/bold white] [{score_color}]{score}/100[/{score_color}]\n"
        f"[bold white]Risk Level  :[/bold white] [{score_color}]{risk}[/{score_color}]"
    )

    console.print()
    console.print(Panel(header_content, title="[bold cyan]Git Mentor - Health Report[/bold cyan]", border_style="cyan", expand=False))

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
