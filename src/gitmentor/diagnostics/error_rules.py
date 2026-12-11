"""Deterministic Git failure rule table for ``gitr why``.

Each rule matches canonical Git ``stderr`` text with a regex and carries a
plain-English explanation plus a concrete fix. Rules are pure data + a pure
matching function — no LLM involvement, no network, no repo mutation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from gitmentor.git.snapshot import RepositorySnapshot


@dataclass(frozen=True)
class ErrorRule:
    """A single deterministic rule mapping Git stderr to an explanation."""

    rule_id: str
    title: str
    pattern: str  # regex searched against captured stderr
    explanation: str
    fix: str
    next_step: Optional[str] = None
    flags: int = field(default=re.IGNORECASE)

    def matches(self, stderr: str) -> bool:
        if not stderr:
            return False
        try:
            return re.search(self.pattern, stderr, self.flags) is not None
        except re.error:
            return False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "title": self.title,
            "explanation": self.explanation,
            "fix": self.fix,
            "next_step": self.next_step,
        }


# Ordered table of canonical Git failures (first match wins).
ERROR_RULES: List[ErrorRule] = [
    ErrorRule(
        rule_id="push_non_fast_forward",
        title="Push rejected (non-fast-forward)",
        pattern=r"non-fast-forward|!\s*\[rejected\].*\(non-fast-forward\)|failed to push some refs",
        explanation=(
            "The remote branch has commits you do not have locally. Git refuses "
            "the push to avoid silently destroying those commits."
        ),
        fix="Integrate the remote changes first: 'git pull --rebase' (or 'git pull --merge'), then push again.",
        next_step='gitr simulate "git push --force"',
    ),
    ErrorRule(
        rule_id="detached_head",
        title="HEAD is detached",
        pattern=r"detached HEAD|not currently on any branch",
        explanation=(
            "You are not on a branch: new commits would only be reachable through "
            "HEAD and can be lost once you switch away."
        ),
        fix="Create or switch to a branch: 'git switch -c <name>' (or 'git checkout -b <name>').",
        next_step="gitr why",
    ),
    ErrorRule(
        rule_id="merge_conflict",
        title="Merge conflict",
        pattern=r"CONFLICT \(|Automatic merge failed|Merge conflict in|you need to resolve",
        explanation=(
            "Both sides changed the same lines and Git cannot pick one automatically; "
            "the merge is paused with conflict markers in the affected files."
        ),
        fix="Edit the conflicted files, remove markers, 'git add <file>', then 'git merge --continue'.",
        next_step="gitr why",
    ),
    ErrorRule(
        rule_id="untracked_overwritten",
        title="Untracked files would be overwritten",
        pattern=r"untracked working tree files would be overwritten",
        explanation=(
            "The operation would write files that already exist locally but are not "
            "tracked, which would permanently overwrite them."
        ),
        fix="Move/rename those files, or add them with 'git add' first, then retry.",
        next_step="gitr why",
    ),
    ErrorRule(
        rule_id="local_changes_overwritten",
        title="Local changes would be overwritten",
        pattern=r"your local changes to the following files would be overwritten|"
                r"would be overwritten by (merge|checkout|switch|rebase)",
        explanation=(
            "You have uncommitted modifications to files the operation needs to "
            "rewrite; Git aborts instead of discarding your work."
        ),
        fix="Commit the changes ('git add -A && git commit') or stash them ('git stash push'), then retry.",
        next_step='gitr simulate "git stash push"',
    ),
    ErrorRule(
        rule_id="divergent_branches",
        title="Branches have diverged",
        pattern=r"have diverged|divergent branches|Your branch and '.*' have diverged",
        explanation=(
            "Local and remote branches each have unique commits, so a plain "
            "'git pull' cannot fast-forward and needs an explicit reconciliation strategy."
        ),
        fix="Run 'git pull --rebase' to replay your commits on top, or 'git pull --merge' to create a merge commit.",
        next_step='gitr simulate "git pull --rebase"',
    ),
    ErrorRule(
        rule_id="no_upstream",
        title="No upstream branch configured",
        pattern=r"no upstream branch|has no upstream branch|no configured push destination",
        explanation=(
            "Git does not know which remote branch this local branch corresponds to, "
            "so plain 'git push'/'git pull' have no default destination."
        ),
        fix="Set the upstream once: 'git push -u origin <branch>'.",
        next_step='gitr simulate "git push -u origin HEAD"',
    ),
    ErrorRule(
        rule_id="rebase_in_progress",
        title="Rebase already in progress",
        pattern=r"rebase in progress|rebase-merge directory|another rebase in progress|"
                r"you must edit your commit",
        explanation=(
            "A previous rebase did not finish (often paused on a conflict or "
            "'edit'); Git locks rebasing until you continue or abort it."
        ),
        fix="Finish with 'git rebase --continue' or roll back with 'git rebase --abort'.",
        next_step="gitr why",
    ),
    ErrorRule(
        rule_id="cannot_lock_ref",
        title="Cannot lock ref",
        pattern=r"cannot lock ref|unable to lock ref|cannot lock 'refs|ref/heads/.*lock",
        explanation=(
            "Another Git process is writing the same ref, or a stale lock file "
            "remains; Git serializes ref updates to protect repository integrity."
        ),
        fix="Wait for the other git process to finish, or remove the stale *.lock file under .git/ if none is running.",
        next_step="gitr doctor",
    ),
    ErrorRule(
        rule_id="nothing_to_commit",
        title="Nothing to commit",
        pattern=r"nothing to commit|nothing added to commit|no changes added to commit",
        explanation=(
            "The index matches the current commit — there are no staged (or "
            "staged-only) changes for this command to record."
        ),
        fix="Stage your work first ('git add <files>'), or verify you edited the expected files.",
        next_step="gitr doctor",
    ),
    ErrorRule(
        rule_id="ssh_permission_denied",
        title="SSH authentication failed (publickey)",
        pattern=r"permission denied \(publickey\)|could not read from remote repository|"
                r"host key verification failed|no supported authentication methods",
        explanation=(
            "The remote rejected your SSH identity: no usable key is offered, the "
            "agent is not loaded, or the server's host key is unknown."
        ),
        fix="Check 'ssh -T git@github.com', load your key ('ssh-add ~/.ssh/id_ed25519'), and verify the remote URL.",
        next_step='gitr explain "git remote -v"',
    ),
    ErrorRule(
        rule_id="index_lock_exists",
        title="index.lock exists",
        pattern=r"index\.lock|another git process seems to be running",
        explanation=(
            "A previous Git command crashed or is still running and left "
            ".git/index.lock behind, blocking all index operations."
        ),
        fix="Ensure no other git process is running, then delete '.git/index.lock'.",
        next_step="gitr doctor",
    ),
    ErrorRule(
        rule_id="unknown_revision",
        title="Unknown revision or path",
        pattern=r"unknown revision or path|ambiguous argument|bad revision|"
                r"not a valid object name|pathspec .* did not match",
        explanation=(
            "The ref, commit, or path you referenced does not exist (typo, "
            "already-deleted branch, or wrong working directory)."
        ),
        fix="Verify with 'git log --oneline -5' and 'git branch -a'; correct the name and retry.",
        next_step="gitr doctor",
    ),
    ErrorRule(
        rule_id="editor_not_found",
        title="Editor failed to launch",
        pattern=r"terminal is dumb|cannot run editor|unable to start editor|"
                r"could not run editor|waiting for your editor",
        explanation=(
            "Git needed an editor (commit message, rebase todo, merge message) "
            "but $GIT_EDITOR/$EDITOR/$VISUAL could not be launched."
        ),
        fix="Set an editor, e.g. 'git config --global core.editor \"vim\"', or use 'git commit -m \"message\"'.",
        next_step='gitr explain "git commit -m"',
    ),
    ErrorRule(
        rule_id="no_such_file_or_directory",
        title="Path does not exist",
        pattern=r"does not exist|no such file or directory",
        explanation="A path given to Git does not exist on disk.",
        fix="Check the path spelling and your current directory, then retry.",
        next_step="gitr doctor",
    ),
    ErrorRule(
        rule_id="not_a_git_repository",
        title="Not a Git repository",
        pattern=r"not a git repository",
        explanation=(
            "The current directory (or a parent) has no .git directory — Git "
            "commands that need a repository cannot run here."
        ),
        fix="Change into an existing repository or initialize one with 'git init'.",
        next_step="gitr explain 'git init'",
    ),
    ErrorRule(
        rule_id="identity_not_configured",
        title="Git identity not configured",
        pattern=r"please tell me who you are|unable to auto-detect email address|empty ident name",
        explanation=(
            "user.name / user.email are not set, so Git cannot stamp commits "
            "with an author identity."
        ),
        fix="Run 'git config --global user.name \"<name>\"' and 'git config --global user.email \"<email>\"'.",
        next_step='gitr explain "git config --global user.name"',
    ),
    ErrorRule(
        rule_id="file_in_use",
        title="File in use by another program",
        pattern=r"the file is being used by another process|unable to remove|"
                r"index\.lock.*permission denied",
        explanation=(
            "An editor, antivirus, or indexer holds the file open, so Git cannot "
            "update it atomically."
        ),
        fix="Close the program holding the file (editor watcher, sync tool) and retry.",
        next_step="gitr doctor",
    ),
]


def match_error(stderr: Optional[str]) -> Optional[ErrorRule]:
    """Returns the first rule matching ``stderr``, or ``None``."""
    if not stderr:
        return None
    for rule in ERROR_RULES:
        if rule.matches(stderr):
            return rule
    return None


def _snapshot_facts(snapshot: Optional[RepositorySnapshot]) -> Dict[str, Any]:
    """Extracts the live repo facts worth combining with a matched rule."""
    if snapshot is None:
        return {}
    ops = snapshot.operations_state or {}
    remote = snapshot.remote_relationship or {}
    diffs = snapshot.diffs or {}
    return {
        "branch": snapshot.branch,
        "working_tree_clean": snapshot.working_tree_clean,
        "merge_in_progress": bool(ops.get("merge_in_progress", False)),
        "rebase_in_progress": bool(ops.get("rebase_in_progress", False)),
        "conflicts": list(ops.get("conflicts", []) or []),
        "tracking_branch": remote.get("tracking_branch"),
        "ahead": remote.get("ahead", 0),
        "behind": remote.get("behind", 0),
        "staged_files": len(diffs.get("staged_files", []) or []),
        "unstaged_modified_files": len(diffs.get("unstaged_modified_files", []) or []),
        "untracked_files": len(diffs.get("untracked_files", []) or []),
    }


def explain_failure(
    stderr: Optional[str],
    snapshot: Optional[RepositorySnapshot] = None,
) -> Dict[str, Any]:
    """Matches ``stderr`` against the rule table and combines the result with
    live ``RepositorySnapshot`` facts into a JSON-serializable payload."""
    rule = match_error(stderr)
    return {
        "matched": rule is not None,
        "rule": rule.to_dict() if rule else None,
        "stderr": stderr or "",
        "repository_facts": _snapshot_facts(snapshot),
    }
