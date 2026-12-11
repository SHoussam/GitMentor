"""Golden-repo verification corpus for deterministic blast-radius simulation and safe execution.

Asserts the core soundness invariant across all 6 destructive Git verbs:
    actual_loss <= predicted_loss  (i.e. predicted_loss >= actual_loss)
Never mocks Git: every test operates on real temporary Git repositories.
"""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path
from typing import Dict, Set

import pytest
from typer.testing import CliRunner

from gitmentor.cli.commands import app
from gitmentor.safety import (
    compute_state_fingerprint,
    create_backup,
    execute_safe_command,
    list_backups,
    prune_backups,
    restore_backup,
    simulate_command,
)

runner = CliRunner()


def _git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=check,
    )


def _init_repo(path: Path) -> Path:
    """Create a real Git repository with deterministic identity and an initial commit."""
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init", "-b", "main")
    _git(path, "config", "user.email", "test@gitmentor.dev")
    _git(path, "config", "user.name", "GitMentor Test")
    (path / "README.md").write_text("initial\n", encoding="utf-8")
    (path / "app.py").write_text("print('v1')\n", encoding="utf-8")
    _git(path, "add", ".")
    _git(path, "commit", "-m", "initial commit")
    return path


def _snapshot_files(repo: Path) -> Dict[str, bytes]:
    """Snapshot all non-.git file contents in the working tree."""
    result: Dict[str, bytes] = {}
    for p in repo.rglob("*"):
        if ".git" in p.parts:
            continue
        if p.is_file():
            result[p.relative_to(repo).as_posix()] = p.read_bytes()
    return result


def _all_reachable_commits(repo: Path) -> Set[str]:
    """Return all commit SHAs currently reachable from any ref or HEAD."""
    proc = _git(repo, "rev-list", "--all", "HEAD", check=False)
    if proc.returncode != 0:
        return set()
    return {line.strip() for line in proc.stdout.splitlines() if line.strip()}


# =====================================================================
# 1. git reset --hard [target]
# =====================================================================
def test_golden_reset_hard_soundness(tmp_path: Path):
    repo = _init_repo(tmp_path / "reset_repo")

    # Add two more commits on main
    (repo / "feature.py").write_text("def f(): return 1\n", encoding="utf-8")
    _git(repo, "add", "feature.py")
    _git(repo, "commit", "-m", "add feature v1")
    commit_2 = _git(repo, "rev-parse", "HEAD").stdout.strip()

    (repo / "feature.py").write_text("def f(): return 2\n", encoding="utf-8")
    _git(repo, "add", "feature.py")
    _git(repo, "commit", "-m", "add feature v2")
    commit_3 = _git(repo, "rev-parse", "HEAD").stdout.strip()

    # Create both unstaged and staged modifications
    (repo / "app.py").write_text("print('dirty unstaged')\n", encoding="utf-8")
    (repo / "README.md").write_text("dirty staged\n", encoding="utf-8")
    _git(repo, "add", "README.md")

    before_files = _snapshot_files(repo)
    before_commits = _all_reachable_commits(repo)

    report = simulate_command(str(repo), "git reset --hard HEAD~2")

    assert report.is_destructive is True
    assert report.risk_level == "critical"

    # Execute actual git command
    _git(repo, "reset", "--hard", "HEAD~2")

    after_files = _snapshot_files(repo)
    after_commits = _all_reachable_commits(repo)

    # Actual lost uncommitted edits (files whose dirty content was reverted)
    actual_lost_dirty_files = {
        f for f in ("app.py", "README.md") if before_files.get(f) != after_files.get(f)
    }
    actual_unreachable_commits = before_commits - after_commits

    assert actual_lost_dirty_files == {"app.py", "README.md"}
    assert actual_unreachable_commits == {commit_2, commit_3}

    # Soundness invariant: predicted_loss >= actual_loss
    assert actual_lost_dirty_files <= set(report.lost_files)
    assert actual_unreachable_commits <= set(report.lost_commits)

    # Verify recovery classifications
    recoveries = {loss.target: loss.recovery for loss in report.predicted_losses}
    assert recoveries["app.py"] == "irreversible"
    assert recoveries["README.md"] == "irreversible"
    assert recoveries[commit_2] == "recoverable_via_reflog"
    assert recoveries[commit_3] == "recoverable_via_reflog"


# =====================================================================
# 2. git clean -fd (and -fdx with ignored files)
# =====================================================================
def test_golden_clean_fd_soundness(tmp_path: Path):
    repo = _init_repo(tmp_path / "clean_repo")

    (repo / ".gitignore").write_text("*.log\n", encoding="utf-8")
    _git(repo, "add", ".gitignore")
    _git(repo, "commit", "-m", "add gitignore")

    # Untracked file, nested untracked directory, and ignored file
    (repo / "scratch.txt").write_text("temp\n", encoding="utf-8")
    nested = repo / "build" / "sub"
    nested.mkdir(parents=True)
    (nested / "artifact.o").write_text("bin\n", encoding="utf-8")
    (repo / "debug.log").write_text("ignored log\n", encoding="utf-8")

    before_files = set(_snapshot_files(repo).keys())
    report = simulate_command(str(repo), "git clean -fd")

    assert report.is_destructive is True
    assert report.risk_level == "critical"

    _git(repo, "clean", "-fd")

    after_files = set(_snapshot_files(repo).keys())
    actual_deleted_files = before_files - after_files

    assert actual_deleted_files == {"scratch.txt", "build/sub/artifact.o"}
    assert "debug.log" in after_files  # ignored file preserved without -x

    # Soundness invariant: predicted_loss >= actual_loss
    assert actual_deleted_files <= set(report.lost_files)
    assert all(loss.recovery == "irreversible" for loss in report.predicted_losses)


def test_golden_clean_fdx_includes_ignored(tmp_path: Path):
    repo = _init_repo(tmp_path / "clean_fdx_repo")
    (repo / ".gitignore").write_text("*.log\n", encoding="utf-8")
    _git(repo, "add", ".gitignore")
    _git(repo, "commit", "-m", "add gitignore")

    (repo / "debug.log").write_text("ignored\n", encoding="utf-8")
    before_files = set(_snapshot_files(repo).keys())

    report = simulate_command(str(repo), "git clean -fdx")
    _git(repo, "clean", "-fdx")

    after_files = set(_snapshot_files(repo).keys())
    actual_deleted_files = before_files - after_files
    assert actual_deleted_files == {"debug.log"}
    assert actual_deleted_files <= set(report.lost_files)


# =====================================================================
# 3. git push --force / --force-with-lease (with bare local remote)
# =====================================================================
def test_golden_push_force_soundness(tmp_path: Path):
    bare_remote = tmp_path / "remote.git"
    bare_remote.mkdir()
    _git(bare_remote, "init", "--bare", "-b", "main")

    local_a = _init_repo(tmp_path / "local_a")
    _git(local_a, "remote", "add", "origin", str(bare_remote))
    _git(local_a, "push", "-u", "origin", "main")

    # Clone a second repo and push two commits to the bare remote
    local_b = tmp_path / "local_b"
    _git(tmp_path, "clone", str(bare_remote), str(local_b))
    _git(local_b, "config", "user.email", "collab@gitmentor.dev")
    _git(local_b, "config", "user.name", "Collaborator")

    (local_b / "collab1.txt").write_text("c1\n", encoding="utf-8")
    _git(local_b, "add", ".")
    _git(local_b, "commit", "-m", "remote commit 1")
    remote_c1 = _git(local_b, "rev-parse", "HEAD").stdout.strip()

    (local_b / "collab2.txt").write_text("c2\n", encoding="utf-8")
    _git(local_b, "add", ".")
    _git(local_b, "commit", "-m", "remote commit 2")
    remote_c2 = _git(local_b, "rev-parse", "HEAD").stdout.strip()
    _git(local_b, "push", "origin", "main")

    # Fetch in local_a so remote commits exist in local object store, then diverge locally
    _git(local_a, "fetch", "origin")
    (local_a / "local_diverge.txt").write_text("diverged\n", encoding="utf-8")
    _git(local_a, "add", ".")
    _git(local_a, "commit", "-m", "local diverged commit")

    remote_commits_before = set(
        _git(bare_remote, "rev-list", "refs/heads/main").stdout.splitlines()
    )

    report = simulate_command(str(local_a), "git push --force origin main")
    assert report.is_destructive is True
    assert report.risk_level == "critical"

    # Execute actual force push
    _git(local_a, "push", "--force", "origin", "main")

    remote_commits_after = set(
        _git(bare_remote, "rev-list", "refs/heads/main").stdout.splitlines()
    )
    actual_overwritten_remote_commits = remote_commits_before - remote_commits_after

    assert actual_overwritten_remote_commits == {remote_c1, remote_c2}
    # Soundness invariant: predicted_loss >= actual_loss
    assert actual_overwritten_remote_commits <= set(report.lost_commits)
    assert "origin/main" in report.affected_refs


# =====================================================================
# 4. git branch -D <branch>
# =====================================================================
def test_golden_branch_delete_soundness(tmp_path: Path):
    repo = _init_repo(tmp_path / "branch_repo")

    _git(repo, "checkout", "-b", "feature/orphan")
    (repo / "orphan1.txt").write_text("o1\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "orphan commit 1")
    orphan_1 = _git(repo, "rev-parse", "HEAD").stdout.strip()

    (repo / "orphan2.txt").write_text("o2\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "orphan commit 2")
    orphan_2 = _git(repo, "rev-parse", "HEAD").stdout.strip()

    _git(repo, "checkout", "main")

    before_commits = _all_reachable_commits(repo)
    report = simulate_command(str(repo), "git branch -D feature/orphan")

    assert report.is_destructive is True
    assert report.risk_level == "high"

    _git(repo, "branch", "-D", "feature/orphan")

    after_commits = _all_reachable_commits(repo)
    actual_orphaned_commits = before_commits - after_commits

    assert actual_orphaned_commits == {orphan_1, orphan_2}
    # Soundness invariant: predicted_loss >= actual_loss
    assert actual_orphaned_commits <= set(report.lost_commits)
    assert "refs/heads/feature/orphan" in report.affected_refs


# =====================================================================
# 5. git stash drop / git stash clear
# =====================================================================
def test_golden_stash_drop_and_clear_soundness(tmp_path: Path):
    repo = _init_repo(tmp_path / "stash_repo")

    # Create stash 1
    (repo / "app.py").write_text("print('stashed 1')\n", encoding="utf-8")
    _git(repo, "stash", "push", "-m", "first stash")

    # Create stash 2
    (repo / "README.md").write_text("stashed 2\n", encoding="utf-8")
    _git(repo, "stash", "push", "-m", "second stash")

    stash0_sha = _git(repo, "rev-parse", "stash@{0}").stdout.strip()
    stash1_sha = _git(repo, "rev-parse", "stash@{1}").stdout.strip()

    # Simulate dropping top stash
    drop_report = simulate_command(str(repo), "git stash drop stash@{0}")
    assert drop_report.is_destructive is True
    assert stash0_sha in drop_report.lost_commits
    assert "README.md" in drop_report.lost_files
    assert "stash@{0}" in drop_report.affected_refs

    # Simulate clearing all stashes
    clear_report = simulate_command(str(repo), "git stash clear")
    assert clear_report.is_destructive is True
    assert {stash0_sha, stash1_sha} <= set(clear_report.lost_commits)
    assert {"README.md", "app.py"} <= set(clear_report.lost_files)

    # Execute actual stash clear
    _git(repo, "stash", "clear")
    assert _git(repo, "stash", "list").stdout.strip() == ""


# =====================================================================
# 6. git checkout -f / git restore / dirty git switch
# =====================================================================
def test_golden_restore_and_checkout_force_soundness(tmp_path: Path):
    repo = _init_repo(tmp_path / "checkout_repo")

    (repo / "app.py").write_text("print('modified locally')\n", encoding="utf-8")
    (repo / "README.md").write_text("modified readme\n", encoding="utf-8")

    # Test git restore on single file
    before_files = _snapshot_files(repo)
    restore_report = simulate_command(str(repo), "git restore app.py")
    assert restore_report.is_destructive is True
    assert "app.py" in restore_report.lost_files
    assert "README.md" not in restore_report.lost_files

    _git(repo, "restore", "app.py")
    after_files = _snapshot_files(repo)
    actual_reverted = {f for f in before_files if before_files[f] != after_files.get(f)}
    assert actual_reverted == {"app.py"}
    assert actual_reverted <= set(restore_report.lost_files)

    # Test git checkout -f on remaining dirty file
    before_files_2 = _snapshot_files(repo)
    checkout_report = simulate_command(str(repo), "git checkout -f")
    assert checkout_report.is_destructive is True
    assert "README.md" in checkout_report.lost_files

    _git(repo, "checkout", "-f")
    after_files_2 = _snapshot_files(repo)
    actual_reverted_2 = {f for f in before_files_2 if before_files_2[f] != after_files_2.get(f)}
    assert actual_reverted_2 == {"README.md"}
    assert actual_reverted_2 <= set(checkout_report.lost_files)


def test_golden_dirty_switch_force_soundness(tmp_path: Path):
    repo = _init_repo(tmp_path / "switch_repo")
    _git(repo, "branch", "other")

    (repo / "app.py").write_text("print('dirty before switch')\n", encoding="utf-8")
    before_files = _snapshot_files(repo)

    report = simulate_command(str(repo), "git switch --discard-changes other")
    assert report.is_destructive is True
    assert "app.py" in report.lost_files

    _git(repo, "switch", "--discard-changes", "other")
    after_files = _snapshot_files(repo)
    actual_reverted = {f for f in before_files if before_files[f] != after_files.get(f)}
    assert actual_reverted == {"app.py"}
    assert actual_reverted <= set(report.lost_files)


# =====================================================================
# 7. TOCTOU fingerprint mismatch rejection (TSK-05)
# =====================================================================
def test_toctou_mismatch_aborts_execution(tmp_path: Path):
    repo = _init_repo(tmp_path / "toctou_repo")
    (repo / "app.py").write_text("print('v2')\n", encoding="utf-8")

    # Step 1: Simulate
    sim = simulate_command(str(repo), "git reset --hard HEAD")

    # Step 2: Mutate repository state AFTER simulation (TOCTOU drift)
    (repo / "README.md").write_text("concurrent edit after simulate!\n", encoding="utf-8")
    new_fp = compute_state_fingerprint(str(repo))
    assert new_fp.digest != sim.fingerprint.digest

    # Step 3: Attempt execution with stale simulation -> MUST ABORT
    result = execute_safe_command(str(repo), "git reset --hard HEAD", simulation=sim)
    assert result.executed is False
    assert result.aborted_reason == "toctou_mismatch"
    assert result.returncode == 2
    assert result.backup is None

    # Confirm neither file was wiped
    assert (repo / "app.py").read_text(encoding="utf-8") == "print('v2')\n"
    assert (repo / "README.md").read_text(encoding="utf-8") == "concurrent edit after simulate!\n"


# =====================================================================
# 8. End-to-end `gitr run --yes` + `gitr undo --apply` + `gitr undo --prune`
# =====================================================================
def test_cli_run_and_undo_restores_exact_head_and_working_tree(tmp_path: Path):
    repo = _init_repo(tmp_path / "run_undo_repo")

    # Add a second commit
    (repo / "extra.py").write_text("x = 42\n", encoding="utf-8")
    _git(repo, "add", "extra.py")
    _git(repo, "commit", "-m", "second commit")
    pre_head = _git(repo, "rev-parse", "HEAD").stdout.strip()

    # Dirty unstaged file, staged file, and untracked file
    (repo / "app.py").write_text("print('unstaged edit')\n", encoding="utf-8")
    (repo / "README.md").write_text("staged edit\n", encoding="utf-8")
    _git(repo, "add", "README.md")
    (repo / "notes.tmp").write_text("untracked note\n", encoding="utf-8")

    pre_files = _snapshot_files(repo)

    # Execute destructive reset via `gitr run --yes --json`
    run_res = runner.invoke(
        app,
        ["run", "git reset --hard HEAD~1", "--yes", "--json", "--path", str(repo)],
    )
    assert run_res.exit_code == 0, run_res.output
    run_data = json.loads(run_res.output)
    assert run_data["executed"] is True
    assert run_data["backup"] is not None
    backup_id = run_data["backup"]["backup_id"]
    assert f"gitr undo --apply {backup_id}" == run_data["recovery_command"]

    # Confirm destructive command actually ran
    post_head = _git(repo, "rev-parse", "HEAD").stdout.strip()
    assert post_head != pre_head
    assert (repo / "app.py").read_text(encoding="utf-8") == "print('v1')\n"

    # List backups via CLI
    list_res = runner.invoke(app, ["undo", "--list", "--json", "--path", str(repo)])
    assert list_res.exit_code == 0
    list_data = json.loads(list_res.output)
    assert any(b["backup_id"] == backup_id for b in list_data["backups"])

    # Restore via `gitr undo --apply <id>`
    undo_res = runner.invoke(
        app,
        ["undo", "--apply", backup_id, "--json", "--path", str(repo)],
    )
    assert undo_res.exit_code == 0, undo_res.output

    # Verify exact pre-command HEAD and file contents are restored!
    restored_head = _git(repo, "rev-parse", "HEAD").stdout.strip()
    assert restored_head == pre_head
    assert _snapshot_files(repo) == pre_files


def test_undo_prune_deletes_expired_backups_only(tmp_path: Path):
    repo = _init_repo(tmp_path / "prune_repo")
    (repo / "app.py").write_text("dirty\n", encoding="utf-8")
    (repo / "temp.txt").write_text("untracked\n", encoding="utf-8")

    now = int(time.time())
    old_ts = now - int(10 * 86400)  # 10 days old (expired under 7d TTL)
    fresh_ts = now - int(1 * 86400)  # 1 day old (valid under 7d TTL)

    old_backup = create_backup(str(repo), label="old", timestamp=old_ts)
    fresh_backup = create_backup(str(repo), label="fresh", timestamp=fresh_ts)

    assert len(list_backups(str(repo), now=now)) == 2

    # Prune via CLI with default 7-day TTL
    prune_res = runner.invoke(app, ["undo", "--prune", "--json", "--path", str(repo)])
    assert prune_res.exit_code == 0, prune_res.output
    prune_data = json.loads(prune_res.output)

    assert old_backup.backup_id in prune_data["pruned"]
    assert fresh_backup.backup_id not in prune_data["pruned"]

    remaining = list_backups(str(repo))
    assert [r.backup_id for r in remaining] == [fresh_backup.backup_id]

    # Verify companion refs of expired backup were also deleted
    for ref in (old_backup.ref, old_backup.worktree_ref, old_backup.untracked_ref):
        if ref:
            check = _git(repo, "show-ref", "--verify", "--quiet", ref, check=False)
            assert check.returncode != 0


# =====================================================================
# 9. Boundary & Non-Destructive Sanity Checks
# =====================================================================
def test_non_destructive_command_is_safe(tmp_path: Path):
    repo = _init_repo(tmp_path / "safe_repo")
    report = simulate_command(str(repo), "git status")
    assert report.is_destructive is False
    assert report.risk_level == "safe"
    assert report.predicted_losses == []
    assert report.lost_files == []
    assert report.lost_commits == []


def test_simulate_invalid_empty_command_raises(tmp_path: Path):
    repo = _init_repo(tmp_path / "err_repo")
    with pytest.raises(ValueError):
        simulate_command(str(repo), "   ")


def test_restore_unknown_backup_raises(tmp_path: Path):
    repo = _init_repo(tmp_path / "missing_backup_repo")
    with pytest.raises(ValueError, match="not found"):
        restore_backup(str(repo), "9999999999-nonexistent")
