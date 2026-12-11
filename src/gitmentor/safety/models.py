"""Data models for deterministic Git blast-radius simulation and safety checks."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any, Dict, List, Optional


class RecoveryClass(str, Enum):
    """Whether a predicted loss can be recovered via Git reflog or is irreversible."""

    RECOVERABLE_VIA_REFLOG = "recoverable_via_reflog"
    IRREVERSIBLE = "irreversible"


class RiskLevel(str, Enum):
    """Risk classification for a simulated Git command."""

    SAFE = "safe"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class StateFingerprint:
    """Deterministic fingerprint of repository HEAD, index, and working-tree state."""

    head_oid: str
    index_tree_oid: str
    status_hash: str
    digest: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class PredictedLoss:
    """A single file, commit, stash, or ref predicted to be lost or overwritten."""

    kind: str
    target: str
    recovery: str  # RecoveryClass value: "recoverable_via_reflog" | "irreversible"
    detail: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ParsedGitCommand:
    """Structured representation of a parsed Git command line."""

    raw: str
    argv: List[str]
    verb: str
    subcommand: Optional[str] = None
    flags: List[str] = field(default_factory=list)
    flag_values: Dict[str, List[str]] = field(default_factory=dict)
    positionals: List[str] = field(default_factory=list)
    pathspecs: List[str] = field(default_factory=list)
    is_destructive: bool = False
    destructive_category: Optional[str] = None

    def has_flag(self, *names: str) -> bool:
        return any(name in self.flags for name in names)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SimulationReport:
    """Deterministic pre-execution blast-radius report for a Git command."""

    repo_path: str
    command: str
    verb: str
    is_destructive: bool
    risk_level: str
    fingerprint: StateFingerprint
    predicted_losses: List[PredictedLoss] = field(default_factory=list)
    lost_files: List[str] = field(default_factory=list)
    lost_commits: List[str] = field(default_factory=list)
    affected_refs: List[str] = field(default_factory=list)
    summary: str = ""
    safer_alternatives: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

    @property
    def irreversible_count(self) -> int:
        return sum(
            1
            for loss in self.predicted_losses
            if loss.recovery == RecoveryClass.IRREVERSIBLE.value
        )

    @property
    def reflog_recoverable_count(self) -> int:
        return sum(
            1
            for loss in self.predicted_losses
            if loss.recovery == RecoveryClass.RECOVERABLE_VIA_REFLOG.value
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "repo_path": self.repo_path,
            "command": self.command,
            "verb": self.verb,
            "is_destructive": self.is_destructive,
            "risk_level": self.risk_level,
            "fingerprint": self.fingerprint.to_dict(),
            "predicted_losses": [loss.to_dict() for loss in self.predicted_losses],
            "lost_files": list(self.lost_files),
            "lost_commits": list(self.lost_commits),
            "affected_refs": list(self.affected_refs),
            "irreversible_count": self.irreversible_count,
            "reflog_recoverable_count": self.reflog_recoverable_count,
            "summary": self.summary,
            "safer_alternatives": list(self.safer_alternatives),
            "warnings": list(self.warnings),
            "notes": list(self.notes),
        }
