import time
from dataclasses import dataclass, asdict
from typing import List, Dict, Any
from gitmentor.git.snapshot import RepositorySnapshot
from gitmentor.diagnostics.checks import (
    CheckStatus,
    Diagnostic,
    CheckResult,
    CheckRegistry,
)


@dataclass
class DiagnosticReport:
    """Comprehensive health and diagnostic evaluation of a Git repository."""
    health_score: int
    risk_level: str
    checks: List[CheckResult]
    diagnostics: List[Diagnostic]
    recommendations: List[str]
    next_steps: List[str]
    execution_time_ms: float
    summary: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "health_score": self.health_score,
            "risk_level": self.risk_level,
            "checks": [c.to_dict() for c in self.checks],
            "diagnostics": [d.to_dict() for d in self.diagnostics],
            "recommendations": self.recommendations,
            "next_steps": self.next_steps,
            "execution_time_ms": self.execution_time_ms,
            "summary": self.summary,
        }


def calculate_health_score(checks: List[CheckResult], snapshot: RepositorySnapshot) -> tuple[int, str]:
    """Calculates repository health score (0-100) and risk level from diagnostic checks."""
    score = 100

    ops = snapshot.operations_state or {}
    conflicts = ops.get("conflicts", [])
    merge_ip = ops.get("merge_in_progress", False)
    rebase_ip = ops.get("rebase_in_progress", False)
    is_detached = snapshot.branch == "DETACHED"

    diffs = snapshot.diffs or {}
    staged = diffs.get("staged_files", [])
    unstaged = diffs.get("unstaged_modified_files", [])
    untracked = diffs.get("untracked_files", [])

    remote = snapshot.remote_relationship or {}
    tracking = remote.get("tracking_branch")
    behind = remote.get("behind", 0)

    # Apply modular penalties
    if conflicts:
        score -= 40
    if merge_ip:
        score -= 25
    if rebase_ip:
        score -= 25
    if is_detached:
        score -= 15
    if tracking and behind > 0:
        score -= 10
    if not tracking and not is_detached:
        score -= 10
    if staged or unstaged or untracked:
        score -= 5

    # Clamp bounds
    score = max(0, min(100, score))

    # Risk level classification
    if score >= 90:
        risk_level = "Low"
    elif score >= 70:
        risk_level = "Medium"
    elif score >= 40:
        risk_level = "High"
    else:
        risk_level = "Critical"

    return score, risk_level


def run_diagnostics(snapshot: RepositorySnapshot) -> DiagnosticReport:
    """Executes all registered diagnostic checks and generates a DiagnosticReport."""
    start_time = time.perf_counter()

    checks = CheckRegistry.get_all_checks()
    check_results: List[CheckResult] = []
    diagnostics: List[Diagnostic] = []
    recommendations: List[str] = []
    next_steps: List[str] = []

    passed_count = 0
    warn_count = 0
    fail_count = 0

    for check in checks:
        result = check.run(snapshot)
        check_results.append(result)

        if result.status == CheckStatus.PASS:
            passed_count += 1
        elif result.status == CheckStatus.WARN:
            warn_count += 1
        elif result.status == CheckStatus.FAIL:
            fail_count += 1

        if result.diagnostic:
            diagnostics.append(result.diagnostic)
            if result.diagnostic.recommendation and result.diagnostic.recommendation not in recommendations:
                recommendations.append(result.diagnostic.recommendation)
            if result.diagnostic.next_step and result.diagnostic.next_step not in next_steps:
                next_steps.append(result.diagnostic.next_step)

    # Health score and risk level calculation
    score, risk_level = calculate_health_score(check_results, snapshot)

    # Summary calculation
    total_checks = len(check_results)
    if passed_count == total_checks:
        summary_str = f"{total_checks}/{total_checks} checks passed"
    else:
        issues = []
        if fail_count > 0:
            issues.append(f"{fail_count} failed")
        if warn_count > 0:
            issues.append(f"{warn_count} warning{'s' if warn_count > 1 else ''}")
        issues_str = ", ".join(issues)
        summary_str = f"{passed_count}/{total_checks} checks passed ({issues_str})"

    elapsed_ms = (time.perf_counter() - start_time) * 1000.0

    return DiagnosticReport(
        health_score=score,
        risk_level=risk_level,
        checks=check_results,
        diagnostics=diagnostics,
        recommendations=recommendations,
        next_steps=next_steps,
        execution_time_ms=round(elapsed_ms, 2),
        summary=summary_str,
    )
