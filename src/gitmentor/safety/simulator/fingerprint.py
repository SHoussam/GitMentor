"""TOCTOU state fingerprint: HEAD + index tree + working-tree status hash."""

from __future__ import annotations

import hashlib
from pathlib import Path

from gitmentor.git.analyzer import get_repo
from gitmentor.safety.models import StateFingerprint
from gitmentor.safety.simulator.common import _run_git


def compute_state_fingerprint(repo_path: str) -> StateFingerprint:
    """Compute a deterministic fingerprint of HEAD, index tree, and working tree status.

    Combines:
    - HEAD OID (`git rev-parse HEAD`, or `"UNBORN"` on an empty repo)
    - Index tree OID (`git write-tree`, falling back to SHA-256 of `git ls-files --stage`
      when the index has unresolved merge conflicts)
    - SHA-256 of `git status --porcelain`
    """
    repo = get_repo(repo_path)
    repo_root = str(Path(repo.working_dir).resolve())

    head_proc = _run_git(repo_root, ["rev-parse", "--verify", "HEAD"])
    head_oid = head_proc.stdout.strip() if head_proc.returncode == 0 else "UNBORN"

    tree_proc = _run_git(repo_root, ["write-tree"])
    if tree_proc.returncode == 0 and tree_proc.stdout.strip():
        index_tree_oid = tree_proc.stdout.strip()
    else:
        stage_proc = _run_git(repo_root, ["ls-files", "--stage"])
        index_tree_oid = hashlib.sha256(stage_proc.stdout.encode("utf-8")).hexdigest()

    status_proc = _run_git(repo_root, ["status", "--porcelain"])
    status_hash = hashlib.sha256(status_proc.stdout.encode("utf-8")).hexdigest()

    combined = f"{head_oid}\n{index_tree_oid}\n{status_hash}".encode("utf-8")
    digest = hashlib.sha256(combined).hexdigest()

    return StateFingerprint(
        head_oid=head_oid,
        index_tree_oid=index_tree_oid,
        status_hash=status_hash,
        digest=digest,
    )
