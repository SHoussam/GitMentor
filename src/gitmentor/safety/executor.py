"""Safe Git command execution with TOCTOU fingerprint verification and automatic backup."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

from gitmentor.git.analyzer import get_repo
from gitmentor.safety.backup import (
    DEFAULT_BACKUP_TTL_DAYS,
    BackupRecord,
    create_backup,
    prune_backups,
)
from gitmentor.safety.models import SimulationReport
from gitmentor.safety.parser import parse_git_command
from gitmentor.safety.simulator import compute_state_fingerprint, simulate_command


class TOCTOUError(RuntimeError):
    """Raised when repository state changes between simulation and execution."""


@dataclass
class ExecutionResult:
    """Outcome of a safe `gitr run` command execution."""

    command: str
    executed: bool
    aborted_reason: Optional[str]
    returncode: int
    stdout: str
    stderr: str
    simulation: SimulationReport
    backup: Optional[BackupRecord] = None
    recovery_command: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "command": self.command,
            "executed": self.executed,
            "aborted_reason": self.aborted_reason,
            "returncode": self.returncode,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "simulation": self.simulation.to_dict(),
            "backup": self.backup.to_dict() if self.backup else None,
            "recovery_command": self.recovery_command,
        }


def execute_safe_command(
    repo_path: str,
    command: str,
    *,
    simulation: Optional[SimulationReport] = None,
    create_backup_ref: bool = True,
    auto_prune: bool = True,
    ttl_days: float = DEFAULT_BACKUP_TTL_DAYS,
    raise_on_toctou: bool = False,
) -> ExecutionResult:
    """Verify state fingerprint (TOCTOU), create a backup ref, and execute the Git command."""
    repo = get_repo(repo_path)
    repo_root = str(Path(repo.working_dir).resolve())

    parsed = parse_git_command(command)
    report = simulation if simulation is not None else simulate_command(repo_root, command)

    # TOCTOU protection: recompute state fingerprint immediately before execution.
    live_fp = compute_state_fingerprint(repo_root)
    if live_fp.digest != report.fingerprint.digest:
        msg = (
            "Repository state changed between simulation and execution "
            f"(expected fingerprint {report.fingerprint.digest[:12]}, "
            f"found {live_fp.digest[:12]}). Aborting to prevent unintended data loss."
        )
        if raise_on_toctou:
            raise TOCTOUError(msg)
        return ExecutionResult(
            command=parsed.raw,
            executed=False,
            aborted_reason="toctou_mismatch",
            returncode=2,
            stdout="",
            stderr=msg,
            simulation=report,
            backup=None,
            recovery_command=None,
        )

    if auto_prune:
        try:
            prune_backups(repo_root, ttl_days=ttl_days)
        except Exception:
            pass

    backup: Optional[BackupRecord] = None
    recovery_command: Optional[str] = None
    if create_backup_ref and report.fingerprint.head_oid != "UNBORN":
        backup = create_backup(repo_root, label=parsed.verb)
        recovery_command = f"gitr undo --apply {backup.backup_id}"

    proc = subprocess.run(
        parsed.argv,
        cwd=repo_root,
        capture_output=True,
        text=True,
    )

    return ExecutionResult(
        command=parsed.raw,
        executed=True,
        aborted_reason=None,
        returncode=proc.returncode,
        stdout=proc.stdout,
        stderr=proc.stderr,
        simulation=report,
        backup=backup,
        recovery_command=recovery_command,
    )
