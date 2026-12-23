import os
import platform
import datetime
import git
from typing import Dict, List, Any


def get_gitr_schema(target_path: str = ".") -> Dict[str, Any]:
    """Generates the comprehensive JSON schema for the gitr all command."""
    try:
        repo = git.Repo(target_path, search_parent_directories=True)
    except git.exc.InvalidGitRepositoryError:
        return {"error": "Not a valid Git repository"}

    # 1. Repository Info m
    git_version = "Unknown"
    try:
        git_version = repo.git.version().replace("git version ", "").strip()
    except Exception:
        pass

    branch_name = "HEAD"
    is_detached = repo.head.is_detached
    tracking = None
    ahead = 0
    behind = 0
    if not is_detached:
        branch_name = repo.active_branch.name
        try:
            tb = repo.active_branch.tracking_branch()
            if tb:
                tracking = tb.name
                ahead = len(list(repo.iter_commits(f"{tb.name}..{branch_name}")))
                behind = len(list(repo.iter_commits(f"{branch_name}..{tb.name}")))
        except Exception:
            pass

    # Working tree
    untracked = repo.untracked_files
    staged = []
    modified = []
    deleted = []
    renamed = []
    
    if repo.head.is_valid():
        try:
            for d in repo.index.diff("HEAD"):
                if d.change_type == 'A': staged.append(d.a_path)
                elif d.change_type == 'D': deleted.append(d.a_path)
                elif d.change_type == 'R': renamed.append(d.b_path)
                else: staged.append(d.a_path)
        except Exception:
            pass
            
    try:
        for d in repo.index.diff(None):
            if d.change_type == 'D': deleted.append(d.a_path)
            elif d.change_type == 'R': renamed.append(d.b_path)
            else: modified.append(d.a_path)
    except Exception:
        pass
        
    deleted = list(set(deleted))
    renamed = list(set(renamed))
    is_clean = not (staged or modified or untracked or deleted or renamed)

    # Operations
    git_dir = repo.git_dir
    conflicts = []
    try:
        conflicts = list(repo.index.unmerged_blobs().keys())
    except Exception:
        pass

    # Head
    head_dict = {}
    if repo.head.is_valid():
        c = repo.head.commit
        dt = datetime.datetime.fromtimestamp(c.committed_date, datetime.timezone.utc)
        head_dict = {
            "commit": c.hexsha[:7],
            "summary": c.summary,
            "author": c.author.name,
            "date": dt.isoformat().replace("+00:00", "Z")
        }

    # Recent Commits
    recent_commits = []
    if repo.head.is_valid():
        try:
            for c in repo.iter_commits('HEAD', max_count=3):
                recent_commits.append({
                    "hash": c.hexsha[:7],
                    "message": c.summary
                })
        except Exception:
            pass

    # Reflog
    reflog = []
    try:
        raw_log = repo.git.reflog('-n', '4')
        for line in raw_log.splitlines():
            if line.strip(): reflog.append(line.strip())
    except Exception:
        pass

    # Stash
    stash_count = 0
    try:
        slist = repo.git.stash('list')
        if slist:
            stash_count = len(slist.splitlines())
    except Exception:
        pass

    # Remotes
    remotes = []
    for rm in repo.remotes:
        remotes.append({
            "name": rm.name,
            "fetch": next(iter(rm.urls), ""),
            "push": next(iter(rm.urls), "")
        })

    # Diff stat
    stats = {"files_changed": 0, "insertions": 0, "deletions": 0}
    if repo.head.is_valid():
        try:
            d_out = repo.git.diff('--shortstat', 'HEAD')
            if d_out:
                for p in d_out.split(','):
                    p = p.strip()
                    if "file" in p: stats["files_changed"] = int(p.split()[0])
                    elif "insertion" in p: stats["insertions"] = int(p.split()[0])
                    elif "deletion" in p: stats["deletions"] = int(p.split()[0])
        except Exception:
            pass

    # Changed files list
    changed_files = []
    for f in modified: changed_files.append({"path": f, "status": "modified", "staged": False})
    for f in staged: changed_files.append({"path": f, "status": "modified", "staged": True})
    for f in deleted: changed_files.append({"path": f, "status": "deleted", "staged": False})
    for f in renamed: changed_files.append({"path": f, "status": "renamed", "staged": False})
    # Deduplicate
    c_files_dict = {}
    for c in changed_files:
        if c["path"] not in c_files_dict or c["staged"]:
            c_files_dict[c["path"]] = c

    # History Graph
    graph = []
    if repo.head.is_valid():
        try:
            out = repo.git.log('--graph', '--oneline', '-n', '6')
            graph = out.splitlines()
        except Exception:
            pass

    # Environment
    shell = os.environ.get("SHELL") or os.environ.get("COMSPEC") or "Unknown"
    if "\\" in shell: shell = shell.split("\\")[-1]
    elif "/" in shell: shell = shell.split("/")[-1]

    # Assembly
    return {
        "repository": {
            "path": repo.working_dir,
            "git_version": git_version,
            "branch": {
                "current": branch_name,
                "tracking": tracking,
                "ahead": ahead,
                "behind": behind,
                "detached_head": is_detached
            },
            "working_tree": {
                "clean": is_clean,
                "modified": modified,
                "staged": staged,
                "untracked": untracked,
                "deleted": deleted,
                "renamed": renamed
            },
            "operations": {
                "merge": os.path.exists(os.path.join(git_dir, "MERGE_HEAD")),
                "rebase": os.path.exists(os.path.join(git_dir, "rebase-apply")) or os.path.exists(os.path.join(git_dir, "rebase-merge")),
                "cherry_pick": os.path.exists(os.path.join(git_dir, "CHERRY_PICK_HEAD")),
                "bisect": os.path.exists(os.path.join(git_dir, "BISECT_START")),
                "conflicts": conflicts
            },
            "head": head_dict,
            "recent_commits": recent_commits,
            "reflog": reflog,
            "stash": {"count": stash_count},
            "remotes": remotes
        },
        "changes": {
            "diff_stat": stats,
            "changed_files": list(c_files_dict.values())
        },
        "history": {
            "graph": graph
        },
        "last_git_commands": [],
        "error": None,
        "environment": {
            "platform": platform.system(),
            "shell": shell,
            "ide": os.environ.get("TERM_PROGRAM", "Terminal")
        }
    }
