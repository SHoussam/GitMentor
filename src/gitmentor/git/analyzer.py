import os
import git
from typing import Dict, List, Any, Optional


def get_repo(target_path: str = ".") -> git.Repo:
    """Helper to safely retrieve the Git repo instance."""
    return git.Repo(target_path, search_parent_directories=True)


def inspect_head_objects(repo: git.Repo) -> Dict[str, Any]:
    """Inspects commit objects, tree objects, sample blob objects, and tags."""
    if repo.head.is_detached and not repo.head.is_valid():
        return {}

    try:
        head_commit = repo.head.commit
        tree_object = head_commit.tree

        blobs = []
        for item in tree_object.traverse(depth=1):
            if item.type == 'blob':
                blobs.append({
                    "path": item.path,
                    "hexsha": item.hexsha,
                    "size": item.size
                })

        tags = [{"name": t.name, "commit": t.commit.hexsha[:7]} for t in repo.tags]

        return {
            "commit": {
                "hexsha": head_commit.hexsha,
                "summary": head_commit.summary,
                "author": head_commit.author.name
            },
            "tree": {
                "hexsha": tree_object.hexsha,
                "total_items": len(list(tree_object.traverse()))
            },
            "sample_blobs": blobs[:5],
            "tags": tags
        }
    except Exception:
        return {}


def get_reflog_entries(repo: git.Repo, max_entries: int = 5) -> List[str]:
    """Retrieves recent Reflog entries for history and recovery exploration."""
    reflog_data = []
    try:
        raw_log = repo.git.reflog('-n', str(max_entries))
        for line in raw_log.splitlines():
            if line.strip():
                reflog_data.append(line.strip())
    except git.GitCommandError:
        pass
    return reflog_data


def get_packfile_info(repo: git.Repo) -> Dict[str, Any]:
    """Retrieves advanced Git internal metrics like packfiles and loose objects."""
    try:
        objects_dir = os.path.join(repo.git_dir, "objects")
        pack_dir = os.path.join(objects_dir, "pack")

        packfiles = []
        if os.path.exists(pack_dir):
            packfiles = [f for f in os.listdir(pack_dir) if f.endswith('.pack')]

        count_objects_raw = repo.git.count_objects(v=True)
        stats = {}
        for line in count_objects_raw.splitlines():
            if ":" in line:
                key, val = line.split(":", 1)
                stats[key.strip()] = val.strip()

        return {
            "packfile_count": len(packfiles),
            "packfiles": packfiles,
            "loose_objects": stats.get("count", "0"),
            "size_pack_kb": stats.get("size-pack", "0"),
            "prune_packable": stats.get("prune-packable", "0")
        }
    except Exception:
        return {
            "packfile_count": 0,
            "packfiles": [],
            "loose_objects": "0",
            "size_pack_kb": "0",
            "prune_packable": "0"
        }


def get_operation_states(repo: git.Repo) -> Dict[str, Any]:
    """Checks for active merge, rebase, or cherry-pick operations and unmerged conflicts."""
    git_dir = repo.git_dir

    merge_in_progress = os.path.exists(os.path.join(git_dir, "MERGE_HEAD"))
    cherry_pick_in_progress = os.path.exists(os.path.join(git_dir, "CHERRY_PICK_HEAD"))
    rebase_in_progress = (
        os.path.exists(os.path.join(git_dir, "rebase-apply")) or
        os.path.exists(os.path.join(git_dir, "rebase-merge"))
    )

    conflicts = []
    try:
        conflicts = list(repo.index.unmerged_blobs().keys())
    except Exception:
        pass

    return {
        "merge_in_progress": merge_in_progress,
        "rebase_in_progress": rebase_in_progress,
        "cherry_pick_in_progress": cherry_pick_in_progress,
        "conflicts": conflicts
    }


def get_diff_summary(repo: git.Repo) -> Dict[str, Any]:
    """Calculates working tree diffs, staged diffs, and untracked files."""
    is_detached = repo.head.is_detached
    head_target = None if is_detached else 'HEAD'

    unstaged_files = []
    try:
        unstaged_diffs = repo.index.diff(None)
        unstaged_files = [d.a_path for d in unstaged_diffs]
    except Exception:
        pass

    staged_files = []
    try:
        if repo.head.is_valid():
            staged_diffs = repo.index.diff(head_target)
            staged_files = [d.a_path for d in staged_diffs]
    except Exception:
        pass

    untracked_files = []
    try:
        untracked_files = repo.untracked_files
    except Exception:
        pass

    return {
        "unstaged_modified_files": unstaged_files,
        "staged_files": staged_files,
        "untracked_files": untracked_files
    }


def get_ahead_behind(repo: git.Repo) -> Dict[str, Any]:
    """Calculates ahead/behind commit counts relative to tracking remote branch."""
    if repo.head.is_detached:
        return {"ahead": 0, "behind": 0, "tracking_branch": None}

    try:
        active_branch = repo.active_branch
        tracking_branch = active_branch.tracking_branch()

        if not tracking_branch:
            return {"ahead": 0, "behind": 0, "tracking_branch": None}

        ahead = len(list(repo.iter_commits(f"{tracking_branch.name}..{active_branch.name}")))
        behind = len(list(repo.iter_commits(f"{active_branch.name}..{tracking_branch.name}")))

        return {
            "ahead": ahead,
            "behind": behind,
            "tracking_branch": tracking_branch.name
        }
    except Exception:
        return {"ahead": 0, "behind": 0, "tracking_branch": None}


def fetch_diagnostics(target_path: str = ".") -> Dict[str, Any]:
    """Combines all granular Git metrics into one unified dictionary."""
    repo = get_repo(target_path)

    branch_name = "DETACHED" if repo.head.is_detached else repo.active_branch.name

    return {
        "repo_path": repo.working_dir,
        "branch": branch_name,
        "objects": inspect_head_objects(repo),
        "reflog": get_reflog_entries(repo, max_entries=5),
        "packfiles": get_packfile_info(repo),
        "operations": get_operation_states(repo),
        "diffs": get_diff_summary(repo),
        "remote_relationship": get_ahead_behind(repo)
    }
