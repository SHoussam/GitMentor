import pytest
import git
from gitmentor.git.analyzer import (
    get_repo,
    get_operation_states,
    get_diff_summary,
    get_ahead_behind,
    get_packfile_info,
    fetch_diagnostics,
)
from gitmentor.git.snapshot import get_repository_snapshot, RepositorySnapshot


def test_get_repo():
    repo = get_repo(".")
    assert isinstance(repo, git.Repo)
    assert not repo.bare


def test_get_operation_states():
    repo = get_repo(".")
    ops = get_operation_states(repo)
    assert "merge_in_progress" in ops
    assert "rebase_in_progress" in ops
    assert "cherry_pick_in_progress" in ops
    assert "conflicts" in ops
    assert isinstance(ops["conflicts"], list)


def test_get_diff_summary():
    repo = get_repo(".")
    diffs = get_diff_summary(repo)
    assert "unstaged_modified_files" in diffs
    assert "staged_files" in diffs
    assert "untracked_files" in diffs


def test_get_repository_snapshot():
    snapshot = get_repository_snapshot(".", reflog_count=3)
    assert isinstance(snapshot, RepositorySnapshot)
    snapshot_dict = snapshot.to_dict()
    assert "repo_path" in snapshot_dict
    assert "branch" in snapshot_dict
    assert "working_tree_clean" in snapshot_dict
    assert "remote_relationship" in snapshot_dict
    assert "operations_state" in snapshot_dict
