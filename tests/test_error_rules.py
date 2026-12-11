"""Tests for the opt-in shell hook, last_error.json loading, and rule matching (TSK-03)."""

import json
from pathlib import Path

import pytest

from gitmentor.cli import hooks
from gitmentor.diagnostics import error_rules
from gitmentor.git.snapshot import RepositorySnapshot


# =======================================================================
# Hook generation
# =======================================================================

def test_generate_hook_bash():
    snippet = hooks.generate_hook("bash")
    assert "git()" in snippet
    assert "command git" in snippet
    assert "_record-failure" in snippet
    assert "gitr init bash" in snippet
    # happy path must not invoke python/gitr
    assert snippet.count("_record-failure") == 1


def test_generate_hook_zsh():
    snippet = hooks.generate_hook("zsh")
    assert "git()" in snippet
    assert "_record-failure" in snippet
    assert "gitr init zsh" in snippet


def test_generate_hook_case_insensitive():
    assert hooks.generate_hook("BASH") == hooks.generate_hook("bash")
    assert hooks.generate_hook(" Zsh ") == hooks.generate_hook("zsh")


def test_generate_hook_unsupported_shell():
    with pytest.raises(ValueError, match="Unsupported shell"):
        hooks.generate_hook("fish")


def test_hook_captures_stderr_and_guards_recording():
    snippet = hooks.generate_hook("bash")
    # stderr is captured to a temp file...
    assert '2>"$__gitr_err"' in snippet
    # ...replayed to the user...
    assert 'cat "$__gitr_err" >&2' in snippet
    # ...and recording only happens on non-zero exit.
    assert '[ "$__gitr_rc" -ne 0 ]' in snippet
    # The wrapper delegates to the real git binary (no recursion).
    assert "command git" in snippet


# =======================================================================
# last_error.json recording / loading
# =======================================================================

@pytest.fixture
def state_home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    return tmp_path / "state" / "gitmentor"


def test_state_dir_respects_xdg_state_home(state_home):
    assert hooks.get_state_dir() == state_home
    assert hooks.get_last_error_path() == state_home / "last_error.json"


def test_state_dir_defaults_to_local_state(monkeypatch):
    monkeypatch.delenv("XDG_STATE_HOME", raising=False)
    expected = Path.home() / ".local" / "state" / "gitmentor"
    assert hooks.get_state_dir() == expected


def test_record_and_load_roundtrip(state_home, tmp_path):
    path = hooks.record_failure(
        command="git push origin main",
        exit_code=1,
        cwd=str(tmp_path),
        stderr_text="! [rejected] main -> main (non-fast-forward)",
        repo=str(tmp_path),
    )
    assert path.exists()
    assert path == state_home / "last_error.json"

    data = hooks.load_last_error()
    assert data["command"] == "git push origin main"
    assert data["exit_code"] == 1
    assert data["cwd"] == str(tmp_path)
    assert data["repo"] == str(tmp_path)
    assert "non-fast-forward" in data["stderr"]
    assert data["timestamp"]  # ISO-8601 UTC


def test_load_missing_file_returns_none(state_home):
    assert hooks.load_last_error() is None


def test_load_corrupt_json_returns_none(state_home):
    state_home.mkdir(parents=True, exist_ok=True)
    (state_home / "last_error.json").write_text("{not json", encoding="utf-8")
    assert hooks.load_last_error() is None


def test_load_rejects_record_from_other_repo(state_home, tmp_path):
    other = tmp_path / "other-repo"
    other.mkdir()
    hooks.record_failure(
        command="git merge",
        exit_code=255,
        cwd=str(other),
        stderr_text="CONFLICT (content)",
        repo=str(other),
    )
    current = tmp_path / "current-repo"
    current.mkdir()
    assert hooks.load_last_error(repo=str(current)) is None
    assert hooks.load_last_error(repo=str(other)) is not None


def test_stderr_is_truncated(state_home, tmp_path):
    huge = "x" * (hooks.MAX_STDERR_CHARS + 5_000)
    hooks.record_failure(
        command="git status",
        exit_code=1,
        cwd=str(tmp_path),
        stderr_text=huge,
        repo=str(tmp_path),
    )
    data = hooks.load_last_error()
    assert len(data["stderr"]) == hooks.MAX_STDERR_CHARS


# =======================================================================
# Rule matching (>= 15 canonical Git errors)
# =======================================================================

CANONICAL_ERRORS = [
    # (rule_id, sample stderr)
    ("push_non_fast_forward",
     "! [rejected]        main -> main (non-fast-forward)\n"
     "error: failed to push some refs to 'https://github.com/x/y.git'"),
    ("detached_head",
     "You are in 'detached HEAD' state. You can look around, make experimental\n"
     "changes and commit them."),
    ("merge_conflict",
     "CONFLICT (content): Merge conflict in file.txt\n"
     "Automatic merge failed; fix conflicts and then commit the result."),
    ("untracked_overwritten",
     "error: The following untracked working tree files would be overwritten by merge:\n"
     "\tnew_file.py\nPlease move or remove them before you merge."),
    ("local_changes_overwritten",
     "error: Your local changes to the following files would be overwritten by checkout:\n"
     "\tapp.py\nPlease commit your changes or stash them before you switch branches."),
    ("divergent_branches",
     "fatal: Not possible to fast-forward, aborting.\n"
     "Your branch and 'origin/main' have diverged,"),
    ("no_upstream",
     "fatal: The current branch feature-x has no upstream branch.\n"
     "To push the current branch and set the remote as upstream, use"),
    ("rebase_in_progress",
     "It seems that there is already a rebase-merge directory for the current branch."),
    ("cannot_lock_ref",
     "fatal: cannot lock ref 'refs/heads/main': ref is locked"),
    ("nothing_to_commit",
     "nothing to commit, working tree clean"),
    ("ssh_permission_denied",
     "git@github.com: Permission denied (publickey).\nfatal: Could not read from remote repository."),
    ("index_lock_exists",
     "fatal: Unable to create '/repo/.git/index.lock': File exists.\n"
     "Another git process seems to be running in this repository."),
    ("unknown_revision",
     "fatal: ambiguous argument 'no-such-branch': unknown revision or path not in the working tree."),
    ("no_such_file_or_directory",
     "fatal: bad config line for config file '.gitconfig', reason: no such file or directory"),
    ("not_a_git_repository",
     "fatal: not a git repository (or any of the parent directories): .git"),
    ("editor_not_found",
     "fatal: could not run editor 'nano': No such file or directory"),
    ("identity_not_configured",
     "*** Please tell me who you are.\n"
     "fatal: unable to auto-detect email address (got 'user@host.(none)')"),
    ("file_in_use",
     "error: cannot update ref 'refs/heads/x': the file is being used by another process"),
]


def test_rule_table_covers_at_least_15_rules():
    assert len(error_rules.ERROR_RULES) >= 15


def test_rule_ids_are_unique():
    ids = [r.rule_id for r in error_rules.ERROR_RULES]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("rule_id,stderr", CANONICAL_ERRORS)
def test_canonical_errors_match_expected_rule(rule_id, stderr):
    rule = error_rules.match_error(stderr)
    assert rule is not None, f"no rule matched: {stderr!r}"
    assert rule.rule_id == rule_id


def test_unmatched_stderr_returns_none():
    assert error_rules.match_error("") is None
    assert error_rules.match_error(None) is None
    assert error_rules.match_error("some totally unrelated output") is None


def test_rule_to_dict_shape():
    rule = error_rules.match_error("fatal: not a git repository")
    d = rule.to_dict()
    assert set(d) == {"rule_id", "title", "explanation", "fix", "next_step"}


# =======================================================================
# Failure explanation combined with live snapshot facts
# =======================================================================

def _snapshot(**overrides):
    base = dict(
        repo_path="/fake/repo",
        branch="main",
        working_tree_clean=False,
        remote_relationship={"tracking_branch": "origin/main", "ahead": 1, "behind": 2},
        local_base_branch=None,
        operations_state={
            "merge_in_progress": False,
            "rebase_in_progress": False,
            "cherry_pick_in_progress": False,
            "conflicts": ["a.txt"],
        },
        diffs={"staged_files": ["a.txt"], "unstaged_modified_files": [], "untracked_files": []},
        head_objects={},
        packfiles_and_storage={},
        reflog=[],
    )
    base.update(overrides)
    return RepositorySnapshot(**base)


def test_explain_failure_combines_rule_with_snapshot_facts():
    stderr = "! [rejected] main -> main (non-fast-forward)"
    result = error_rules.explain_failure(stderr, _snapshot())

    assert result["matched"] is True
    assert result["rule"]["rule_id"] == "push_non_fast_forward"
    facts = result["repository_facts"]
    assert facts["branch"] == "main"
    assert facts["behind"] == 2
    assert facts["conflicts"] == ["a.txt"]
    assert facts["working_tree_clean"] is False
    # JSON-serializable payload
    json.dumps(result)


def test_explain_failure_without_match_still_returns_facts():
    result = error_rules.explain_failure("mystery error", _snapshot())
    assert result["matched"] is False
    assert result["rule"] is None
    assert result["repository_facts"]["branch"] == "main"


def test_explain_failure_without_snapshot():
    result = error_rules.explain_failure("fatal: not a git repository", None)
    assert result["matched"] is True
    assert result["repository_facts"] == {}
