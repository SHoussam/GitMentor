"""Shared read-only Git helpers used by every simulator verb module."""

from __future__ import annotations

import subprocess
from typing import List, Sequence, Tuple


def _run_git(
    repo_root: str, args: Sequence[str], check: bool = False
) -> subprocess.CompletedProcess[str]:
    """Run a read-only Git plumbing or dry-run subprocess in repo_root."""
    return subprocess.run(
        ["git", *args],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=check,
    )


def _get_modified_files(repo_root: str) -> Tuple[List[str], List[str]]:
    """Return (unstaged_modified_files, staged_files) via git diff."""
    unstaged_proc = _run_git(repo_root, ["diff", "--name-only"])
    unstaged = [
        line.strip()
        for line in unstaged_proc.stdout.splitlines()
        if line.strip()
    ]

    staged_proc = _run_git(repo_root, ["diff", "--cached", "--name-only"])
    staged = [
        line.strip()
        for line in staged_proc.stdout.splitlines()
        if line.strip()
    ]
    return unstaged, staged


def _rev_list_commits(repo_root: str, rev_args: Sequence[str]) -> List[Tuple[str, str]]:
    """Return list of (full_sha, subject) from git rev-list."""
    proc = _run_git(repo_root, ["rev-list", "--format=%H%x00%s", *rev_args])
    if proc.returncode != 0:
        return []

    commits: List[Tuple[str, str]] = []
    for line in proc.stdout.splitlines():
        if line.startswith("commit "):
            continue
        if "\x00" in line:
            sha, subject = line.split("\x00", 1)
            commits.append((sha.strip(), subject.strip()))
    return commits


def _dedupe_preserve_order(items: Sequence[str]) -> List[str]:
    seen: set[str] = set()
    out: List[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out
