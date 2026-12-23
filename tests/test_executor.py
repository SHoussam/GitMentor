"""Tests for the hardened safe executor (TSK-03).

Covers:
* a failed backup aborts BEFORE the destructive command runs,
* prune failures are surfaced as warnings instead of silently swallowed,
* the optional ``timeout`` parameter and explicit ``TimeoutExpired`` handling.
"""

from __future__ import annotations

import subprocess
import time
import warnings
from pathlib import Path

import pytest

from gitmentor.safety import executor as executor_module
from gitmentor.safety.executor import (
    BACKUP_FAILURE_EXIT_CODE,
    TIMEOUT_EXIT_CODE,
    execute_safe_command,
)


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=True,
    )


def _init_repo(path: Path) -> Path:
    """Create a real Git repository with an initial commit and one dirty file."""
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init", "-b", "main")
    _git(path, "config", "user.email", "test@gitmentor.dev")
    _git(path, "config", "user.name", "GitMentor Test")
    (path / "app.py").write_text("print('v1')\n", encoding="utf-8")
    _git(path, "add", ".")
    _git(path, "commit", "-m", "initial commit")
    # Dirty tracked file that `git reset --hard` would destroy.
    (path / "app.py").write_text("print('dirty work in progress')\n", encoding="utf-8")
    return path


def _backup_refs(repo: Path) -> list[str]:
    proc = _git(repo, "for-each-ref", "--format=%(refname)", "refs/gitr/backup")
    return [line for line in proc.stdout.splitlines() if line.strip()]


# ------------------------------------------------------- backup-failure abort


def test_backup_failure_aborts_before_running_command(tmp_path, monkeypatch):
    repo = _init_repo(tmp_path / "repo")
    dirty_before = (repo / "app.py").read_text(encoding="utf-8")

    def explode(*args, **kwargs):
        raise OSError("simulated backup failure (refs/gitr locked)")

    monkeypatch.setattr(executor_module, "create_backup", explode)

    result = execute_safe_command(str(repo), "git reset --hard HEAD")

    assert result.executed is False
    assert result.aborted_reason == "backup_failed"
    assert result.returncode != 0
    assert result.returncode == BACKUP_FAILURE_EXIT_CODE
    assert "NOT executed" in result.stderr
    assert "simulated backup failure" in result.stderr
    assert result.backup is None
    assert result.recovery_command is None

    # The destructive command never ran: the dirty file is untouched.
    assert (repo / "app.py").read_text(encoding="utf-8") == dirty_before
    assert _git(repo, "status", "--porcelain").stdout.strip() == "M app.py"
    assert _backup_refs(repo) == []


def test_backup_failure_result_serializes_to_json(tmp_path, monkeypatch):
    repo = _init_repo(tmp_path / "repo")
    monkeypatch.setattr(
        executor_module, "create_backup", lambda *a, **k: (_ for _ in ()).throw(OSError("nope"))
    )

    result = execute_safe_command(str(repo), "git clean -fd")
    payload = result.to_dict()

    assert payload["executed"] is False
    assert payload["aborted_reason"] == "backup_failed"
    assert payload["backup"] is None
    assert payload["recovery_command"] is None


def test_command_runs_when_backup_succeeds(tmp_path, monkeypatch):
    repo = _init_repo(tmp_path / "repo")

    result = execute_safe_command(str(repo), "git reset --hard HEAD")

    assert result.executed is True
    assert result.aborted_reason is None
    assert result.returncode == 0
    assert result.backup is not None
    assert result.recovery_command.startswith("gitr undo --apply ")
    assert _git(repo, "status", "--porcelain").stdout.strip() == ""


def test_backup_disabled_still_runs_command(tmp_path, monkeypatch):
    repo = _init_repo(tmp_path / "repo")

    def explode(*args, **kwargs):
        raise OSError("should not be called")

    monkeypatch.setattr(executor_module, "create_backup", explode)

    result = execute_safe_command(
        str(repo), "git reset --hard HEAD", create_backup_ref=False
    )

    assert result.executed is True
    assert result.backup is None
    assert _git(repo, "status", "--porcelain").stdout.strip() == ""


# ------------------------------------------------------------ prune warnings


def test_prune_failure_warns_but_command_still_runs(tmp_path, monkeypatch):
    repo = _init_repo(tmp_path / "repo")

    def explode(*args, **kwargs):
        raise OSError("simulated prune failure")

    monkeypatch.setattr(executor_module, "prune_backups", explode)

    with pytest.warns(RuntimeWarning, match="prune failure"):
        result = execute_safe_command(str(repo), "git reset --hard HEAD")

    assert result.executed is True
    assert result.returncode == 0
    assert result.backup is not None


def test_prune_success_does_not_warn(tmp_path):
    repo = _init_repo(tmp_path / "repo")

    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        result = execute_safe_command(str(repo), "git reset --hard HEAD")

    assert result.executed is True
    assert [w for w in record if issubclass(w.category, RuntimeWarning)] == []


# --------------------------------------------------------------- timeouts


def test_optional_timeout_kills_slow_command(tmp_path):
    repo = _init_repo(tmp_path / "repo")

    # A pre-commit hook that outlives the timeout makes `git commit` slow
    # deterministically, without any network access.
    hook = repo / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\nsleep 5\n", encoding="utf-8")
    hook.chmod(0o755)

    started = time.monotonic()
    result = execute_safe_command(str(repo), 'git commit -m "slow"', timeout=1)
    elapsed = time.monotonic() - started

    assert result.executed is True
    assert result.returncode == TIMEOUT_EXIT_CODE
    assert "timed out after 1s" in result.stderr
    assert elapsed < 5, f"timeout did not kill the command in time ({elapsed:.1f}s)"
    # Nothing new was committed: the hook never let the commit through.
    log_lines = [ln for ln in _git(repo, "log", "--oneline").stdout.splitlines() if ln]
    assert len(log_lines) == 1


def test_default_timeout_is_none(tmp_path):
    """Interactive commands must not be killed: no timeout by default."""
    repo = _init_repo(tmp_path / "repo")

    result = execute_safe_command(str(repo), "git status")

    assert result.executed is True
    assert result.returncode == 0
    assert "timed out" not in result.stderr
