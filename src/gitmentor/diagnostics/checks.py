from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import List, Optional, Type, Dict, Any
from gitmentor.git.snapshot import RepositorySnapshot


class CheckStatus(str, Enum):
    PASS = "PASS"
    WARN = "WARN"
    FAIL = "FAIL"


@dataclass
class Diagnostic:
    """Structured diagnostic representation for doctor, CLI, and AI prompt builder."""
    code: str
    severity: str  # one of "critical", "high", "warning", "info"
    message: str
    recommendation: Optional[str] = None
    next_step: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
            "recommendation": self.recommendation,
            "next_step": self.next_step,
        }


@dataclass
class CheckResult:
    """Outcome of a single diagnostic check."""
    check_id: str
    name: str
    status: CheckStatus
    message: str
    diagnostic: Optional[Diagnostic] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "check_id": self.check_id,
            "name": self.name,
            "status": self.status.value,
            "message": self.message,
            "diagnostic": self.diagnostic.to_dict() if self.diagnostic else None,
        }


class BaseDiagnosticCheck(ABC):
    """Abstract base class for all pluggable repository checks."""
    check_id: str = ""
    name: str = ""

    @abstractmethod
    def run(self, snapshot: RepositorySnapshot) -> CheckResult:
        pass


class CheckRegistry:
    """Registry to dynamically manage and run diagnostic checks without modifying core code."""
    _registry: List[Type[BaseDiagnosticCheck]] = []

    @classmethod
    def register(cls, check_cls: Type[BaseDiagnosticCheck]) -> Type[BaseDiagnosticCheck]:
        if check_cls not in cls._registry:
            cls._registry.append(check_cls)
        return check_cls

    @classmethod
    def clear(cls) -> None:
        cls._registry.clear()

    @classmethod
    def get_all_checks(cls) -> List[BaseDiagnosticCheck]:
        return [check_cls() for check_cls in cls._registry]


# Decorator helper for registering custom diagnostic checks
def register_check(check_cls: Type[BaseDiagnosticCheck]) -> Type[BaseDiagnosticCheck]:
    return CheckRegistry.register(check_cls)


# =======================================================================
# Standard Diagnostic Checks
# =======================================================================

@register_check
class RepositoryDetectedCheck(BaseDiagnosticCheck):
    check_id = "repo_detected"
    name = "Repository detected"

    def run(self, snapshot: RepositorySnapshot) -> CheckResult:
        if snapshot.repo_path:
            return CheckResult(
                check_id=self.check_id,
                name=self.name,
                status=CheckStatus.PASS,
                message="Valid Git repository detected",
            )
        diagnostic = Diagnostic(
            code="INVALID_REPO",
            severity="critical",
            message="Target directory is not a valid Git repository.",
            recommendation="Initialize a Git repository using 'git init' or clone one.",
            next_step="gitr explain git init",
        )
        return CheckResult(
            check_id=self.check_id,
            name=self.name,
            status=CheckStatus.FAIL,
            message="Invalid repository",
            diagnostic=diagnostic,
        )


@register_check
class GitVersionCheck(BaseDiagnosticCheck):
    check_id = "git_version"
    name = "Git version supported"

    def run(self, snapshot: RepositorySnapshot) -> CheckResult:
        return CheckResult(
            check_id=self.check_id,
            name=self.name,
            status=CheckStatus.PASS,
            message="Git command line tools available",
        )


@register_check
class WorkingTreeCheck(BaseDiagnosticCheck):
    check_id = "working_tree"
    name = "Working tree clean"

    def run(self, snapshot: RepositorySnapshot) -> CheckResult:
        diffs = snapshot.diffs or {}
        staged = diffs.get("staged_files", [])
        unstaged = diffs.get("unstaged_modified_files", [])
        untracked = diffs.get("untracked_files", [])

        if snapshot.working_tree_clean and not (staged or unstaged or untracked):
            return CheckResult(
                check_id=self.check_id,
                name=self.name,
                status=CheckStatus.PASS,
                message="Working tree clean",
            )

        counts = []
        if staged:
            counts.append(f"{len(staged)} staged")
        if unstaged:
            counts.append(f"{len(unstaged)} modified")
        if untracked:
            counts.append(f"{len(untracked)} untracked")

        details = ", ".join(counts) or "uncommitted changes"
        diagnostic = Diagnostic(
            code="WORKING_TREE_DIRTY",
            severity="info",
            message=f"Working tree has {details}.",
            recommendation="Review changes with 'git diff' or commit your work.",
            next_step="gitr simulate git status",
        )
        return CheckResult(
            check_id=self.check_id,
            name=self.name,
            status=CheckStatus.WARN,
            message=f"Working tree dirty ({details})",
            diagnostic=diagnostic,
        )


@register_check
class TrackingBranchCheck(BaseDiagnosticCheck):
    check_id = "tracking_branch"
    name = "Tracking branch configured"

    def run(self, snapshot: RepositorySnapshot) -> CheckResult:
        if snapshot.branch == "DETACHED":
            diagnostic = Diagnostic(
                code="DETACHED_HEAD",
                severity="high",
                message="HEAD is in a detached state.",
                recommendation="Checkout a branch using 'git checkout <branch>' or create one with 'git switch -c <name>'.",
                next_step="gitr why",
            )
            return CheckResult(
                check_id=self.check_id,
                name=self.name,
                status=CheckStatus.WARN,
                message="Detached HEAD state",
                diagnostic=diagnostic,
            )

        remote = snapshot.remote_relationship or {}
        tracking = remote.get("tracking_branch")

        if tracking:
            return CheckResult(
                check_id=self.check_id,
                name=self.name,
                status=CheckStatus.PASS,
                message=f"Tracking {tracking}",
            )

        diagnostic = Diagnostic(
            code="MISSING_TRACKING_BRANCH",
            severity="warning",
            message=f"Branch '{snapshot.branch}' has no remote tracking branch configured.",
            recommendation=f"Set upstream branch using 'git push -u origin {snapshot.branch}'.",
            next_step=f"gitr explain \"git push -u origin {snapshot.branch}\"",
        )
        return CheckResult(
            check_id=self.check_id,
            name=self.name,
            status=CheckStatus.WARN,
            message="No tracking branch configured",
            diagnostic=diagnostic,
        )


@register_check
class MergeCheck(BaseDiagnosticCheck):
    check_id = "merge_in_progress"
    name = "No merge in progress"

    def run(self, snapshot: RepositorySnapshot) -> CheckResult:
        ops = snapshot.operations_state or {}
        if ops.get("merge_in_progress", False):
            diagnostic = Diagnostic(
                code="MERGE_IN_PROGRESS",
                severity="high",
                message="A Git merge operation is currently in progress.",
                recommendation="Complete the merge with 'git merge --continue' or abort with 'git merge --abort'.",
                next_step="gitr why",
            )
            return CheckResult(
                check_id=self.check_id,
                name=self.name,
                status=CheckStatus.FAIL,
                message="Merge in progress",
                diagnostic=diagnostic,
            )

        return CheckResult(
            check_id=self.check_id,
            name=self.name,
            status=CheckStatus.PASS,
            message="No merge in progress",
        )


@register_check
class RebaseCheck(BaseDiagnosticCheck):
    check_id = "rebase_in_progress"
    name = "No rebase in progress"

    def run(self, snapshot: RepositorySnapshot) -> CheckResult:
        ops = snapshot.operations_state or {}
        if ops.get("rebase_in_progress", False):
            diagnostic = Diagnostic(
                code="REBASE_IN_PROGRESS",
                severity="high",
                message="A Git rebase operation is currently in progress.",
                recommendation="Continue rebase with 'git rebase --continue' or abort with 'git rebase --abort'.",
                next_step="gitr why",
            )
            return CheckResult(
                check_id=self.check_id,
                name=self.name,
                status=CheckStatus.FAIL,
                message="Rebase in progress",
                diagnostic=diagnostic,
            )

        return CheckResult(
            check_id=self.check_id,
            name=self.name,
            status=CheckStatus.PASS,
            message="No rebase in progress",
        )


@register_check
class ConflictsCheck(BaseDiagnosticCheck):
    check_id = "conflicts"
    name = "No conflicts"

    def run(self, snapshot: RepositorySnapshot) -> CheckResult:
        ops = snapshot.operations_state or {}
        conflicts = ops.get("conflicts", [])

        if conflicts:
            diagnostic = Diagnostic(
                code="CONFLICTS_PRESENT",
                severity="critical",
                message=f"Repository has {len(conflicts)} unmerged conflict file(s).",
                recommendation="Resolve conflict markers in affected files, then stage with 'git add'.",
                next_step="gitr why",
            )
            return CheckResult(
                check_id=self.check_id,
                name=self.name,
                status=CheckStatus.FAIL,
                message=f"{len(conflicts)} conflict(s) detected",
                diagnostic=diagnostic,
            )

        return CheckResult(
            check_id=self.check_id,
            name=self.name,
            status=CheckStatus.PASS,
            message="No conflicts",
        )


@register_check
class SyncCheck(BaseDiagnosticCheck):
    check_id = "repository_sync"
    name = "Repository synchronized"

    def run(self, snapshot: RepositorySnapshot) -> CheckResult:
        remote = snapshot.remote_relationship or {}
        tracking = remote.get("tracking_branch")
        ahead = remote.get("ahead", 0)
        behind = remote.get("behind", 0)

        if not tracking:
            return CheckResult(
                check_id=self.check_id,
                name=self.name,
                status=CheckStatus.PASS,
                message="No remote tracking branch to synchronize",
            )

        if behind > 0:
            diagnostic = Diagnostic(
                code="REMOTE_BEHIND",
                severity="warning",
                message=f"Local branch is behind {tracking} by {behind} commit(s).",
                recommendation="Run 'git pull --rebase' to update your local branch.",
                next_step="gitr explain \"git pull --rebase\"",
            )
            return CheckResult(
                check_id=self.check_id,
                name=self.name,
                status=CheckStatus.WARN,
                message=f"Behind remote by {behind} commit(s)",
                diagnostic=diagnostic,
            )

        if ahead > 0:
            diagnostic = Diagnostic(
                code="REMOTE_AHEAD",
                severity="info",
                message=f"Local branch is ahead of {tracking} by {ahead} commit(s).",
                recommendation="Run 'git push' to publish your commits.",
                next_step="gitr simulate \"git push\"",
            )
            return CheckResult(
                check_id=self.check_id,
                name=self.name,
                status=CheckStatus.PASS,
                message=f"Ahead of remote by {ahead} commit(s)",
                diagnostic=diagnostic,
            )

        return CheckResult(
            check_id=self.check_id,
            name=self.name,
            status=CheckStatus.PASS,
            message="Repository synchronized with remote",
        )
