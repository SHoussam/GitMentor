import json
import typer
import git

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

app = typer.Typer(
    help="Git Mentor Probe - Low-level repository inspection and JSON generation.",
    no_args_is_help = True,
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
# Internal Low-Level Commands (Hidden from standard --help)
# =======================================================================

@app.command(name="snapshot")
@app.command(name="all")
def snapshot_command(
    target_path: str = typer.Argument(".", help="Path to the target Git repository"),
):
    """Generate a complete, deduplicated JSON schema representing the repository state."""
    data = get_gitr_schema(target_path)
    print(json.dumps(data, indent=2))
    if "error" in data and data["error"]:
        raise typer.Exit(code=1)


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