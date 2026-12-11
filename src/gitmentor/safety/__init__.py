"""Deterministic Git safety engine: command parsing, blast-radius simulation, backup & execution."""

from gitmentor.safety.backup import (
    BACKUP_REF_PREFIX,
    DEFAULT_BACKUP_TTL_DAYS,
    UNTRACKED_REF_PREFIX,
    WORKTREE_REF_PREFIX,
    BackupRecord,
    create_backup,
    list_backups,
    prune_backups,
    restore_backup,
)
from gitmentor.safety.executor import (
    ExecutionResult,
    TOCTOUError,
    execute_safe_command,
)
from gitmentor.safety.models import (
    ParsedGitCommand,
    PredictedLoss,
    RecoveryClass,
    RiskLevel,
    SimulationReport,
    StateFingerprint,
)
from gitmentor.safety.parser import parse_git_command
from gitmentor.safety.simulator import compute_state_fingerprint, simulate_command

__all__ = [
    "BACKUP_REF_PREFIX",
    "BackupRecord",
    "DEFAULT_BACKUP_TTL_DAYS",
    "ExecutionResult",
    "ParsedGitCommand",
    "PredictedLoss",
    "RecoveryClass",
    "RiskLevel",
    "SimulationReport",
    "StateFingerprint",
    "TOCTOUError",
    "UNTRACKED_REF_PREFIX",
    "WORKTREE_REF_PREFIX",
    "compute_state_fingerprint",
    "create_backup",
    "execute_safe_command",
    "list_backups",
    "parse_git_command",
    "prune_backups",
    "restore_backup",
    "simulate_command",
]
