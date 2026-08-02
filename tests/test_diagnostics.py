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
    calculate_health_score,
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


def test_clean_repository_health_score(clean_snapshot):
    report = run_diagnostics(clean_snapshot)
    assert report.health_score == 100
    assert report.risk_level == "Low"
    assert "8/8 checks passed" in report.summary
    assert report.execution_time_ms >= 0


def test_dirty_working_tree_penalty(clean_snapshot):
    clean_snapshot.working_tree_clean = False
    clean_snapshot.diffs["unstaged_modified_files"] = ["file1.py"]

    report = run_diagnostics(clean_snapshot)
    assert report.health_score == 95
    assert report.risk_level == "Low"
    assert any(d.code == "WORKING_TREE_DIRTY" for d in report.diagnostics)


def test_behind_remote_penalty(clean_snapshot):
    clean_snapshot.remote_relationship["behind"] = 3

    report = run_diagnostics(clean_snapshot)
    assert report.health_score == 90
    assert report.risk_level == "Low"
    assert any(d.code == "REMOTE_BEHIND" for d in report.diagnostics)
    assert any("git pull --rebase" in r for r in report.recommendations)


def test_conflicts_and_active_merge_penalty(clean_snapshot):
    clean_snapshot.operations_state["merge_in_progress"] = True
    clean_snapshot.operations_state["conflicts"] = ["conflict_file.py"]

    report = run_diagnostics(clean_snapshot)
    # Penalties: -40 for conflicts, -25 for merge_in_progress = score 35
    assert report.health_score == 35
    assert report.risk_level == "Critical"
    assert any(d.code == "CONFLICTS_PRESENT" for d in report.diagnostics)
    assert any(d.code == "MERGE_IN_PROGRESS" for d in report.diagnostics)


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
