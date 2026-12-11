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

# Severity taxonomy ordered from most to least severe.
SEVERITY_LEVELS = ("critical", "high", "warning", "info")

# Legacy / alternate severity spellings mapped onto the taxonomy.
_SEVERITY_ALIASES = {
    "critical": "critical",
    "error": "critical",
    "err": "critical",
    "high": "high",
    "warning": "warning",
    "warn": "warning",
    "info": "info",
    "information": "info",
}

# Findings that block normal Git operations -> state "Blocked".
BLOCKING_CODES = {
    "INVALID_REPO",
    "CONFLICTS_PRESENT",
    "MERGE_IN_PROGRESS",
    "REBASE_IN_PROGRESS",
}

# Findings that need attention but do not block -> state "Attention Needed".
ATTENTION_CODES = {
    "DETACHED_HEAD",
    "MISSING_TRACKING_BRANCH",
    "REMOTE_BEHIND",
}


@dataclass
class DiagnosticReport:
    """Severity-based diagnostic evaluation of a Git repository.

    Replaces the old arbitrary 0-100 health score: ordinary mid-edit work
    (modified/untracked files) is reported as informational findings and a
    'Modified' state label, never as a health defect.
    """
    state: str  # "Clean" | "Modified" | "Attention Needed" | "Blocked"
    severity_counts: Dict[str, int]  # keys: critical, high, warning, info
    checks: List[CheckResult]
    diagnostics: List[Diagnostic]
    recommendations: List[str]
    next_steps: List[str]
    execution_time_ms: float
    summary: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "state": self.state,
            "severity_counts": dict(self.severity_counts),
            "checks": [c.to_dict() for c in self.checks],
            "diagnostics": [d.to_dict() for d in self.diagnostics],
            "recommendations": self.recommendations,
            "next_steps": self.next_steps,
            "execution_time_ms": self.execution_time_ms,
            "summary": self.summary,
        }


def normalize_severity(severity: str) -> str:
    """Maps a raw severity string onto the critical/high/warning/info taxonomy."""
    return _SEVERITY_ALIASES.get((severity or "").strip().lower(), "warning")


def calculate_severity_counts(diagnostics: List[Diagnostic]) -> Dict[str, int]:
    """Counts findings per severity level (critical, high, warning, info)."""
    counts = {level: 0 for level in SEVERITY_LEVELS}
    for diag in diagnostics:
        counts[normalize_severity(diag.severity)] += 1
    return counts


def classify_state(
    snapshot: RepositorySnapshot, diagnostics: List[Diagnostic]
) -> str:
    """Derives a deterministic repository state label from live facts.

    Priority: Blocked > Attention Needed > Modified > Clean.
    Dirty working trees from ordinary development classify as 'Modified',
    not as a defect.
    """
    codes = {d.code for d in diagnostics}

    if codes & BLOCKING_CODES:
        return "Blocked"
    if codes & ATTENTION_CODES:
        return "Attention Needed"

    diffs = snapshot.diffs or {}
    dirty = any(
        diffs.get(key)
        for key in ("staged_files", "unstaged_modified_files", "untracked_files")
    )
    if dirty or not snapshot.working_tree_clean:
        return "Modified"

    return "Clean"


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
    info_count = 0

    for check in checks:
        result = check.run(snapshot)
        check_results.append(result)

        if result.status == CheckStatus.PASS:
            passed_count += 1
        elif result.status == CheckStatus.WARN:
            # A WARN check backed by an informational diagnostic (e.g. an
            # ordinary dirty working tree) is not counted as a warning.
            diag_severity = (
                normalize_severity(result.diagnostic.severity)
                if result.diagnostic
                else "warning"
            )
            if diag_severity == "info":
                info_count += 1
            else:
                warn_count += 1
        elif result.status == CheckStatus.FAIL:
            fail_count += 1

        if result.diagnostic:
            diagnostics.append(result.diagnostic)
            if result.diagnostic.recommendation and result.diagnostic.recommendation not in recommendations:
                recommendations.append(result.diagnostic.recommendation)
            if result.diagnostic.next_step and result.diagnostic.next_step not in next_steps:
                next_steps.append(result.diagnostic.next_step)

    # Severity counts and repository state label (no arbitrary 0-100 score)
    severity_counts = calculate_severity_counts(diagnostics)
    state = classify_state(snapshot, diagnostics)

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
        if info_count > 0:
            issues.append(f"{info_count} informational")
        issues_str = ", ".join(issues)
        summary_str = f"{passed_count}/{total_checks} checks passed ({issues_str})"

    elapsed_ms = (time.perf_counter() - start_time) * 1000.0

    return DiagnosticReport(
        state=state,
        severity_counts=severity_counts,
        checks=check_results,
        diagnostics=diagnostics,
        recommendations=recommendations,
        next_steps=next_steps,
        execution_time_ms=round(elapsed_ms, 2),
        summary=summary_str,
    )
