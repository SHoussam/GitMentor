import json
import typer
import git
from typing import Optional
from gitmentor.git.analyzer import (
    get_repo,
    inspect_head_objects,
    get_reflog_entries,
    get_packfile_info,
    get_operation_states,
    get_diff_summary,
    get_ahead_behind,
    fetch_diagnostics,
)
from gitmentor.git.snapshot import get_repository_snapshot
from gitmentor.cli.formatter import render_doctor_report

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


# -------------------------------------------------------------------
# Doctor Command
# -------------------------------------------------------------------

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


# -------------------------------------------------------------------
# Repository Snapshot Command
# -------------------------------------------------------------------

@app.command(name="snapshot")
@app.command(name="all")
def snapshot_command(
    target_path: str = typer.Argument(".", help="Path to the target Git repository"),
    reflog_count: int = typer.Option(5, "--reflog-count", "-c", help="Number of reflog entries to include"),
):
    """
    Generate a complete, deduplicated RepositorySnapshot as JSON.
    """
    try:
        snapshot = get_repository_snapshot(target_path, reflog_count=reflog_count)
        print(json.dumps(snapshot.to_dict(), indent=2))
    except git.exc.InvalidGitRepositoryError:
        print(json.dumps({"error": f"'{target_path}' is not a valid Git repository"}, indent=2))
        raise typer.Exit(code=1)


# -------------------------------------------------------------------
# Granular State Inspection Commands
# -------------------------------------------------------------------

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
