"""Blast-radius simulation for `git branch -D <branch>`."""

from __future__ import annotations

from typing import List

from gitmentor.safety.models import (
    ParsedGitCommand,
    PredictedLoss,
    RecoveryClass,
    RiskLevel,
    SimulationReport,
    StateFingerprint,
)
from gitmentor.safety.simulator.common import (
    _dedupe_preserve_order,
    _rev_list_commits,
    _run_git,
)


def _simulate_branch_delete(
    repo_root: str, parsed: ParsedGitCommand, fingerprint: StateFingerprint
) -> SimulationReport:
    branches = parsed.positionals
    losses: List[PredictedLoss] = []
    lost_commits: List[str] = []
    affected_refs: List[str] = []
    warnings: List[str] = []
    notes: List[str] = []

    if not branches:
        warnings.append("No target branch specified for deletion.")

    for branch in branches:
        ref = f"refs/heads/{branch}"
        verify = _run_git(repo_root, ["rev-parse", "--verify", ref])
        if verify.returncode != 0:
            warnings.append(f"Branch '{branch}' does not exist.")
            continue

        affected_refs.append(ref)
        # Commits reachable from this branch that are NOT reachable from any other ref.
        orphaned = _rev_list_commits(
            repo_root, [ref, "--not", f"--exclude={ref}", "--all"]
        )
        for sha, subject in orphaned:
            losses.append(
                PredictedLoss(
                    kind="orphaned_commit",
                    target=sha,
                    recovery=RecoveryClass.RECOVERABLE_VIA_REFLOG.value,
                    detail=f"Unmerged commit on branch '{branch}': {subject}",
                )
            )
            lost_commits.append(sha)

    lost_commits = _dedupe_preserve_order(lost_commits)
    risk = RiskLevel.HIGH.value if lost_commits else RiskLevel.LOW.value
    if affected_refs and not lost_commits:
        notes.append("All commits on target branch(es) are reachable from other refs.")

    summary = (
        f"Force-deleting branch(es) {', '.join(branches) or '(none)'} will orphan "
        f"{len(lost_commits)} unmerged commit(s)."
    )

    return SimulationReport(
        repo_path=repo_root,
        command=parsed.raw,
        verb=parsed.verb,
        is_destructive=True,
        risk_level=risk,
        fingerprint=fingerprint,
        predicted_losses=losses,
        lost_files=[],
        lost_commits=lost_commits,
        affected_refs=affected_refs,
        summary=summary,
        safer_alternatives=[
            f"git branch -d {' '.join(branches)}  # refuses if branch has unmerged commits".strip(),
            f"git tag archive/{branches[0]} {branches[0]}  # preserve pointer before deleting"
            if branches
            else "git branch -d <branch>",
        ],
        warnings=warnings,
        notes=notes,
    )
