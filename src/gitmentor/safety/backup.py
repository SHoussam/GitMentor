"""Expiring safety backup refs (`refs/gitr/backup/*`) and one-command undo."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from gitmentor.git.analyzer import get_repo

BACKUP_REF_PREFIX = "refs/gitr/backup/"
WORKTREE_REF_PREFIX = "refs/gitr/backup-worktree/"
UNTRACKED_REF_PREFIX = "refs/gitr/backup-untracked/"
DEFAULT_BACKUP_TTL_DAYS = 7.0


@dataclass
class BackupRecord:
    """Metadata for a single GitMentor safety backup ref."""

    backup_id: str
    ref: str
    head_oid: str
    created_at: int
    age_seconds: float
    has_worktree_backup: bool
    has_untracked_backup: bool
    worktree_ref: Optional[str] = None
    untracked_ref: Optional[str] = None

    @property
    def age_human(self) -> str:
        secs = int(self.age_seconds)
        if secs < 60:
            return f"{secs}s ago"
        if secs < 3600:
            return f"{secs // 60}m ago"
        if secs < 86400:
            return f"{secs // 3600}h ago"
        return f"{secs // 86400}d ago"

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["age_human"] = self.age_human
        return data


def _run_git(
    repo_root: str,
    args: Sequence[str],
    *,
    env: Optional[Dict[str, str]] = None,
    text: bool = True,
) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=repo_root,
        capture_output=True,
        text=text,
        env=env,
    )


def _slugify(label: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", (label or "backup").strip().lower()).strip("-")
    return (cleaned or "backup")[:32]


def _ref_exists(repo_root: str, ref: str) -> bool:
    return _run_git(repo_root, ["show-ref", "--verify", "--quiet", ref]).returncode == 0


def _capture_untracked_commit(repo_root: str, backup_id: str) -> Optional[str]:
    """Capture untracked files into a Git commit object using a temporary index."""
    ls_proc = _run_git(
        repo_root, ["ls-files", "--others", "--exclude-standard", "-z"], text=False
    )
    if ls_proc.returncode != 0 or not ls_proc.stdout:
        return None

    paths = [p.decode("utf-8", errors="surrogateescape") for p in ls_proc.stdout.split(b"\x00") if p]
    if not paths:
        return None

    fd, tmp_index = tempfile.mkstemp(prefix="gitr-idx-")
    os.close(fd)
    # Remove the empty file so Git initializes a fresh index cleanly.
    try:
        os.unlink(tmp_index)
    except OSError:
        pass

    env = dict(os.environ)
    env["GIT_INDEX_FILE"] = tmp_index
    try:
        add_proc = _run_git(repo_root, ["update-index", "--add", "--", *paths], env=env)
        if add_proc.returncode != 0:
            return None

        tree_proc = _run_git(repo_root, ["write-tree"], env=env)
        if tree_proc.returncode != 0 or not tree_proc.stdout.strip():
            return None
        tree_oid = tree_proc.stdout.strip()

        commit_proc = _run_git(
            repo_root,
            ["commit-tree", tree_oid, "-m", f"gitr untracked backup {backup_id}"],
            env=env,
        )
        if commit_proc.returncode != 0 or not commit_proc.stdout.strip():
            return None
        return commit_proc.stdout.strip()
    finally:
        try:
            os.unlink(tmp_index)
        except OSError:
            pass


def _restore_untracked_commit(repo_root: str, untracked_ref: str) -> None:
    """Restore untracked files stored in an untracked backup commit to repo_root."""
    ls_proc = _run_git(repo_root, ["ls-tree", "-r", "-z", untracked_ref], text=False)
    if ls_proc.returncode != 0 or not ls_proc.stdout:
        return

    for entry in ls_proc.stdout.split(b"\x00"):
        if not entry or b"\t" not in entry:
            continue
        meta, raw_path = entry.split(b"\t", 1)
        parts = meta.decode("ascii", errors="ignore").split()
        if len(parts) < 3:
            continue
        blob_oid = parts[2]
        rel_path = raw_path.decode("utf-8", errors="surrogateescape")

        blob_proc = _run_git(repo_root, ["cat-file", "blob", blob_oid], text=False)
        if blob_proc.returncode != 0:
            continue

        dest = Path(repo_root) / rel_path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(blob_proc.stdout)


def create_backup(
    repo_path: str,
    label: str = "manual",
    *,
    timestamp: Optional[int] = None,
) -> BackupRecord:
    """Create a safety snapshot under `refs/gitr/backup/<unix_ts>-<slug>`.

    - Always stores `HEAD` at `refs/gitr/backup/<id>`.
    - If tracked files or index are dirty, runs `git stash create` (non-destructive)
      and stores the resulting stash commit at `refs/gitr/backup-worktree/<id>`.
    - If untracked files exist, snapshots them into `refs/gitr/backup-untracked/<id>`.
    """
    repo = get_repo(repo_path)
    repo_root = str(Path(repo.working_dir).resolve())

    head_proc = _run_git(repo_root, ["rev-parse", "--verify", "HEAD"])
    if head_proc.returncode != 0 or not head_proc.stdout.strip():
        raise RuntimeError("Cannot create backup ref: repository has no commits (unborn HEAD).")
    head_oid = head_proc.stdout.strip()

    ts = int(timestamp if timestamp is not None else time.time())
    slug = _slugify(label)
    backup_id = f"{ts}-{slug}"

    # Ensure uniqueness if multiple backups happen within the same second.
    suffix = 1
    while _ref_exists(repo_root, f"{BACKUP_REF_PREFIX}{backup_id}"):
        backup_id = f"{ts}-{slug}-{suffix}"
        suffix += 1

    ref = f"{BACKUP_REF_PREFIX}{backup_id}"
    upd = _run_git(repo_root, ["update-ref", ref, head_oid])
    if upd.returncode != 0:
        raise RuntimeError(f"Failed to create backup ref {ref}: {upd.stderr.strip()}")

    worktree_ref: Optional[str] = None
    stash_proc = _run_git(repo_root, ["stash", "create", f"gitr backup {backup_id}"])
    if stash_proc.returncode == 0 and stash_proc.stdout.strip():
        stash_oid = stash_proc.stdout.strip()
        wt_ref = f"{WORKTREE_REF_PREFIX}{backup_id}"
        wt_upd = _run_git(repo_root, ["update-ref", wt_ref, stash_oid])
        if wt_upd.returncode == 0:
            worktree_ref = wt_ref

    untracked_ref: Optional[str] = None
    untracked_oid = _capture_untracked_commit(repo_root, backup_id)
    if untracked_oid:
        ut_ref = f"{UNTRACKED_REF_PREFIX}{backup_id}"
        ut_upd = _run_git(repo_root, ["update-ref", ut_ref, untracked_oid])
        if ut_upd.returncode == 0:
            untracked_ref = ut_ref

    now = time.time()
    return BackupRecord(
        backup_id=backup_id,
        ref=ref,
        head_oid=head_oid,
        created_at=ts,
        age_seconds=max(0.0, now - ts),
        has_worktree_backup=worktree_ref is not None,
        has_untracked_backup=untracked_ref is not None,
        worktree_ref=worktree_ref,
        untracked_ref=untracked_ref,
    )


def _parse_timestamp_from_id(backup_id: str) -> int:
    head = backup_id.split("-", 1)[0]
    try:
        return int(head)
    except ValueError:
        return 0


def list_backups(
    repo_path: str, *, now: Optional[float] = None
) -> List[BackupRecord]:
    """List all GitMentor backup refs sorted newest-first."""
    repo = get_repo(repo_path)
    repo_root = str(Path(repo.working_dir).resolve())

    proc = _run_git(
        repo_root,
        ["for-each-ref", "--format=%(refname)%00%(objectname)", BACKUP_REF_PREFIX],
    )
    if proc.returncode != 0:
        return []

    current_time = float(now if now is not None else time.time())
    records: List[BackupRecord] = []

    for line in proc.stdout.splitlines():
        if "\x00" not in line:
            continue
        ref, head_oid = line.split("\x00", 1)
        backup_id = ref.removeprefix(BACKUP_REF_PREFIX)
        created_at = _parse_timestamp_from_id(backup_id)

        wt_ref = f"{WORKTREE_REF_PREFIX}{backup_id}"
        ut_ref = f"{UNTRACKED_REF_PREFIX}{backup_id}"
        has_wt = _ref_exists(repo_root, wt_ref)
        has_ut = _ref_exists(repo_root, ut_ref)

        records.append(
            BackupRecord(
                backup_id=backup_id,
                ref=ref,
                head_oid=head_oid.strip(),
                created_at=created_at,
                age_seconds=max(0.0, current_time - created_at),
                has_worktree_backup=has_wt,
                has_untracked_backup=has_ut,
                worktree_ref=wt_ref if has_wt else None,
                untracked_ref=ut_ref if has_ut else None,
            )
        )

    records.sort(key=lambda r: (r.created_at, r.backup_id), reverse=True)
    return records


def restore_backup(repo_path: str, backup_id: str) -> BackupRecord:
    """Restore repository HEAD, index, working tree, and untracked files from backup_id."""
    repo = get_repo(repo_path)
    repo_root = str(Path(repo.working_dir).resolve())

    ref = f"{BACKUP_REF_PREFIX}{backup_id}"
    verify = _run_git(repo_root, ["rev-parse", "--verify", ref])
    if verify.returncode != 0 or not verify.stdout.strip():
        raise ValueError(f"Backup '{backup_id}' not found.")

    head_oid = verify.stdout.strip()
    reset_proc = _run_git(repo_root, ["reset", "--hard", head_oid])
    if reset_proc.returncode != 0:
        raise RuntimeError(
            f"Failed to reset HEAD to backup '{backup_id}': {reset_proc.stderr.strip()}"
        )

    wt_ref = f"{WORKTREE_REF_PREFIX}{backup_id}"
    has_wt = _ref_exists(repo_root, wt_ref)
    if has_wt:
        apply_proc = _run_git(repo_root, ["stash", "apply", "--index", wt_ref])
        if apply_proc.returncode != 0:
            fallback = _run_git(repo_root, ["stash", "apply", wt_ref])
            if fallback.returncode != 0:
                raise RuntimeError(
                    f"HEAD restored, but failed to reapply working-tree backup '{backup_id}': "
                    f"{fallback.stderr.strip()}"
                )

    ut_ref = f"{UNTRACKED_REF_PREFIX}{backup_id}"
    has_ut = _ref_exists(repo_root, ut_ref)
    if has_ut:
        _restore_untracked_commit(repo_root, ut_ref)

    created_at = _parse_timestamp_from_id(backup_id)
    return BackupRecord(
        backup_id=backup_id,
        ref=ref,
        head_oid=head_oid,
        created_at=created_at,
        age_seconds=max(0.0, time.time() - created_at),
        has_worktree_backup=has_wt,
        has_untracked_backup=has_ut,
        worktree_ref=wt_ref if has_wt else None,
        untracked_ref=ut_ref if has_ut else None,
    )


def prune_backups(
    repo_path: str,
    *,
    ttl_days: float = DEFAULT_BACKUP_TTL_DAYS,
    now: Optional[float] = None,
) -> List[str]:
    """Delete expired backup refs older than `ttl_days` so `git gc` can reclaim objects."""
    repo = get_repo(repo_path)
    repo_root = str(Path(repo.working_dir).resolve())

    ttl_seconds = max(0.0, ttl_days * 86400.0)
    records = list_backups(repo_root, now=now)
    pruned: List[str] = []

    for rec in records:
        if rec.age_seconds >= ttl_seconds:
            _run_git(repo_root, ["update-ref", "-d", rec.ref])
            if rec.worktree_ref:
                _run_git(repo_root, ["update-ref", "-d", rec.worktree_ref])
            if rec.untracked_ref:
                _run_git(repo_root, ["update-ref", "-d", rec.untracked_ref])
            pruned.append(rec.backup_id)

    return pruned
