import sys
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.tree import Tree
from typing import Dict, Any

# Ensure UTF-8 output encoding on Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

console = Console(safe_box=True)



def render_doctor_report(snapshot: Dict[str, Any]) -> None:
    """Renders a beautiful, human-readable repository health report using Rich."""
    repo_path = snapshot.get("repo_path", "Unknown")
    branch = snapshot.get("branch", "Unknown")
    clean = snapshot.get("working_tree_clean", False)

    # Operations & conflicts
    ops = snapshot.get("operations_state", {})
    merge_ip = ops.get("merge_in_progress", False)
    rebase_ip = ops.get("rebase_in_progress", False)
    cherry_ip = ops.get("cherry_pick_in_progress", False)
    conflicts = ops.get("conflicts", [])

    # Diffs
    diffs = snapshot.get("diffs", {})
    staged = diffs.get("staged_files", [])
    unstaged = diffs.get("unstaged_modified_files", [])
    untracked = diffs.get("untracked_files", [])

    # Remote
    remote_info = snapshot.get("remote_relationship", {})
    tracking = remote_info.get("tracking_branch")
    ahead = remote_info.get("ahead", 0)
    behind = remote_info.get("behind", 0)

    # Storage
    storage = snapshot.get("packfiles_and_storage", {})
    reflog = snapshot.get("reflog", [])

    # Build Header Panel
    status_badge = "[bold green]🟢 Clean[/bold green]" if clean else "[bold yellow]🟡 Modified[/bold yellow]"
    if merge_ip or rebase_ip or conflicts:
        status_badge = "[bold red]🔴 Action Required (Conflict / Active Operation)[/bold red]"

    header_text = (
        f"[bold]Repository:[/bold] {repo_path}\n"
        f"[bold]Active Branch:[/bold] [cyan]{branch}[/cyan]\n"
        f"[bold]Status:[/bold] {status_badge}"
    )
    console.print(Panel(header_text, title="🩺 [bold magenta]Git Mentor AI - Doctor Report[/bold magenta]", expand=False))

    # Main Grid Layout / Tables
    grid = Table.grid(expand=True, padding=(0, 2))
    grid.add_column(ratio=1)
    grid.add_column(ratio=1)

    # Left Column: Branch & Diffs summary
    diff_tree = Tree("📁 [bold]Working Tree Overview[/bold]")
    if staged:
        staged_branch = diff_tree.add(f"[bold green]Staged Files ({len(staged)})[/bold green]")
        for f in staged[:5]:
            staged_branch.add(f"[green]+ {f}[/green]")
        if len(staged) > 5:
            staged_branch.add(f"[dim]... and {len(staged) - 5} more[/dim]")
    else:
        diff_tree.add("[dim]No staged changes[/dim]")

    if unstaged:
        unstaged_branch = diff_tree.add(f"[bold yellow]Unstaged Changes ({len(unstaged)})[/bold yellow]")
        for f in unstaged[:5]:
            unstaged_branch.add(f"[yellow]M {f}[/yellow]")
        if len(unstaged) > 5:
            unstaged_branch.add(f"[dim]... and {len(unstaged) - 5} more[/dim]")
    else:
        diff_tree.add("[dim]No unstaged modifications[/dim]")

    if untracked:
        untracked_branch = diff_tree.add(f"[bold magenta]Untracked Files ({len(untracked)})[/bold magenta]")
        for f in untracked[:5]:
            untracked_branch.add(f"[magenta]? {f}[/magenta]")
        if len(untracked) > 5:
            untracked_branch.add(f"[dim]... and {len(untracked) - 5} more[/dim]")

    # Right Column: Operations & Remote Status
    ops_tree = Tree("⚙️ [bold]Operations & Remote Tracking[/bold]")
    if merge_ip:
        ops_tree.add("[bold red]⚠️ Merge in progress[/bold red]")
    if rebase_ip:
        ops_tree.add("[bold red]⚠️ Rebase in progress[/bold red]")
    if cherry_ip:
        ops_tree.add("[bold red]⚠️ Cherry-pick in progress[/bold red]")
    if conflicts:
        conf_branch = ops_tree.add(f"[bold red]❌ Conflicts detected ({len(conflicts)})[/bold red]")
        for c in conflicts:
            conf_branch.add(f"[red]conflict: {c}[/red]")
    if not (merge_ip or rebase_ip or cherry_ip or conflicts):
        ops_tree.add("[green]✓ No active state operations or conflicts[/green]")

    if tracking:
        remote_branch = ops_tree.add(f"[cyan]Tracking: {tracking}[/cyan]")
        remote_branch.add(f"Ahead: [bold green]{ahead}[/bold green] commit(s)")
        remote_branch.add(f"Behind: [bold yellow]{behind}[/bold yellow] commit(s)")
    else:
        ops_tree.add("[dim]No remote tracking branch set[/dim]")

    console.print(Panel(diff_tree, title="[bold]Files & Diffs[/bold]"))
    console.print(Panel(ops_tree, title="[bold]Remote & Operations[/bold]"))

    # Bottom Section: Storage & Reflog summary
    if reflog:
        reflog_table = Table(title="📜 Recent Reflog History", show_header=True, header_style="bold blue")
        reflog_table.add_column("Entry", style="dim")
        for entry in reflog[:4]:
            reflog_table.add_row(entry)
        console.print(reflog_table)

    # Health Recommendations
    recommendations = []
    if conflicts:
        recommendations.append("[bold red]• Resolve merge conflicts before committing or continuing.[/bold red]")
    if merge_ip:
        recommendations.append("[yellow]• A merge operation is currently active. Use 'git merge --continue' or 'git merge --abort'.[/yellow]")
    if rebase_ip:
        recommendations.append("[yellow]• A rebase operation is currently active. Use 'git rebase --continue' or 'git rebase --abort'.[/yellow]")
    if behind > 0:
        recommendations.append(f"[cyan]• Your local branch is behind remote by {behind} commit(s). Consider pulling standard updates.[/cyan]")
    if ahead > 0:
        recommendations.append(f"[green]• You have {ahead} local commit(s) ready to push.[/green]")

    if recommendations:
        console.print(Panel("\n".join(recommendations), title="💡 [bold yellow]Doctor Recommendations[/bold yellow]", expand=False))
    else:
        console.print("[bold green]✓ Repository is healthy and operating normally.[/bold green]")
