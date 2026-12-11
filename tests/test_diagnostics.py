import pytest
from gitmentor.git.snapshot import RepositorySnapshot
from gitmentor.diagnostics.checks import (
    CheckStatus,
    Diagnostic,
    CheckResult,
    BaseDiagnosticCheck,
    CheckRegistry,
    WorkingTreeCheck,
    MergeCheck,
    RebaseCheck,
    ConflictsCheck,
    SyncCheck,
    TrackingBranchCheck,
)
from gitmentor.diagnostics.engine import (
    run_diagnostics,
    calculate_severity_counts,
    classify_state,
    DiagnosticReport,
)


@pytest.fixture
def clean_snapshot():
    return RepositorySnapshot(
        repo_path="/fake/repo",
        branch="main",
        working_tree_clean=True,
        remote_relationship={"tracking_branch": "origin/main", "ahead": 0, "behind": 0},
        local_base_branch=None,
        operations_state={
            "merge_in_progress": False,
            "rebase_in_progress": False,
            "cherry_pick_in_progress": False,
            "conflicts": [],
        },
        diffs={"staged_files": [], "unstaged_modified_files": [], "untracked_files": []},
        head_objects={},
        packfiles_and_storage={},
        reflog=[],
    )


def test_clean_repository_severity_model(clean_snapshot):
    report = run_diagnostics(clean_snapshot)
    assert report.state == "Clean"
    assert report.severity_counts == {"critical": 0, "high": 0, "warning": 0, "info": 0}
    assert "8/8 checks passed" in report.summary
    assert report.execution_time_ms >= 0
    # The scalar 0-100 model must be gone
    assert not hasattr(report, "health_score")
    assert not hasattr(report, "risk_level")


def test_dirty_working_tree_is_informational_not_unhealthy(clean_snapshot):
    """Ordinary mid-edit work must classify as 'Modified' + info, never as a defect."""
    clean_snapshot.working_tree_clean = False
    clean_snapshot.diffs["unstaged_modified_files"] = ["file1.py"]
    clean_snapshot.diffs["untracked_files"] = ["new_file.py"]

    report = run_diagnostics(clean_snapshot)
    assert report.state == "Modified"
    assert report.severity_counts["info"] >= 1
    assert report.severity_counts["critical"] == 0
    assert report.severity_counts["high"] == 0
    assert report.severity_counts["warning"] == 0
    assert any(d.code == "WORKING_TREE_DIRTY" for d in report.diagnostics)
    assert all(d.severity == "info" for d in report.diagnostics if d.code == "WORKING_TREE_DIRTY")


def test_behind_remote_is_warning(clean_snapshot):
    clean_snapshot.remote_relationship["behind"] = 3

    report = run_diagnostics(clean_snapshot)
    assert report.state == "Attention Needed"
    assert report.severity_counts["warning"] >= 1
    assert report.severity_counts["critical"] == 0
    assert any(d.code == "REMOTE_BEHIND" for d in report.diagnostics)
    assert any("git pull --rebase" in r for r in report.recommendations)


def test_conflicts_and_active_merge_are_blocking(clean_snapshot):
    clean_snapshot.operations_state["merge_in_progress"] = True
    clean_snapshot.operations_state["conflicts"] = ["conflict_file.py"]

    report = run_diagnostics(clean_snapshot)
    assert report.state == "Blocked"
    assert report.severity_counts["critical"] >= 1  # conflicts
    assert report.severity_counts["high"] >= 1  # merge in progress
    assert any(d.code == "CONFLICTS_PRESENT" for d in report.diagnostics)
    assert any(d.code == "MERGE_IN_PROGRESS" for d in report.diagnostics)


def test_detached_head_is_high_severity(clean_snapshot):
    clean_snapshot.branch = "DETACHED"

    report = run_diagnostics(clean_snapshot)
    assert report.state == "Attention Needed"
    assert report.severity_counts["high"] >= 1
    detached = [d for d in report.diagnostics if d.code == "DETACHED_HEAD"]
    assert detached and detached[0].severity == "high"


def test_severity_counts_and_state_helpers():
    from gitmentor.diagnostics.checks import Diagnostic

    diags = [
        Diagnostic(code="A", severity="critical", message="m"),
        Diagnostic(code="B", severity="error", message="m"),  # legacy alias -> critical
        Diagnostic(code="C", severity="warning", message="m"),
        Diagnostic(code="D", severity="info", message="m"),
    ]
    counts = calculate_severity_counts(diags)
    assert counts == {"critical": 2, "high": 0, "warning": 1, "info": 1}


def test_custom_diagnostic_check_registration(clean_snapshot):
    class CustomCheck(BaseDiagnosticCheck):
        check_id = "custom_test_check"
        name = "Custom check"

        def run(self, snapshot: RepositorySnapshot) -> CheckResult:
            return CheckResult(
                check_id=self.check_id,
                name=self.name,
                status=CheckStatus.PASS,
                message="Custom check passed",
            )

    CheckRegistry.register(CustomCheck)
    report = run_diagnostics(clean_snapshot)
    assert any(c.check_id == "custom_test_check" for c in report.checks)
