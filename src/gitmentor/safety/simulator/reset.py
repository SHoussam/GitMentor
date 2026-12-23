"""Blast-radius simulation for `git reset --hard [target]`."""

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
    _get_modified_files,
    _rev_list_commits,
    _run_git,
)


def _simulate_reset_hard(
    repo_root: str, parsed: ParsedGitCommand, fingerprint: StateFingerprint
) -> SimulationReport:
    target = parsed.positionals[0] if parsed.positionals else "HEAD"
    losses: List[PredictedLoss] = []
    lost_files: List[str] = []
    lost_commits: List[str] = []
    affected_refs: List[str] = []
    warnings: List[str] = []
    notes: List[str] = []

    unstaged, staged = _get_modified_files(repo_root)
    for path in unstaged:
        losses.append(
            PredictedLoss(
                kind="modified_file",
                target=path,
                recovery=RecoveryClass.IRREVERSIBLE.value,
                detail="Unstaged working-tree modifications will be permanently discarded.",
            )
        )
        lost_files.append(path)

    for path in staged:
        losses.append(
            PredictedLoss(
                kind="staged_file",
                target=path,
                recovery=RecoveryClass.IRREVERSIBLE.value,
                detail="Staged index changes will be permanently discarded.",
            )
        )
        lost_files.append(path)

    target_proc = _run_git(repo_root, ["rev-parse", "--verify", f"{target}^{{commit}}"])
    if target_proc.returncode != 0:
        warnings.append(f"Target revision '{target}' could not be resolved.")
    else:
        target_oid = target_proc.stdout.strip()
        if fingerprint.head_oid != "UNBORN" and target_oid != fingerprint.head_oid:
            branch_proc = _run_git(repo_root, ["symbolic-ref", "--short", "HEAD"])
            if branch_proc.returncode == 0 and branch_proc.stdout.strip():
                affected_refs.append(f"refs/heads/{branch_proc.stdout.strip()}")
            else:
                affected_refs.append("HEAD")

            # Commits reachable from HEAD that will no longer be reachable from target.
            dropped = _rev_list_commits(repo_root, [f"{target_oid}..HEAD"])
            for sha, subject in dropped:
                losses.append(
                    PredictedLoss(
                        kind="unreachable_commit",
                        target=sha,
                        recovery=RecoveryClass.RECOVERABLE_VIA_REFLOG.value,
                        detail=subject,
                    )
                )
                lost_commits.append(sha)

    lost_files = _dedupe_preserve_order(lost_files)
    lost_commits = _dedupe_preserve_order(lost_commits)

    if lost_files:
        risk = RiskLevel.CRITICAL.value
    elif lost_commits:
        risk = RiskLevel.HIGH.value
    else:
        risk = RiskLevel.LOW.value
        notes.append("Working tree and index are clean and HEAD matches target; no data loss predicted.")

    summary = (
        f"git reset --hard {target} will discard {len(lost_files)} modified/staged file(s) "
        f"irreversibly and detach {len(lost_commits)} commit(s) from the current branch."
    )

    return SimulationReport(
        repo_path=repo_root,
        command=parsed.raw,
        verb=parsed.verb,
        is_destructive=True,
        risk_level=risk,
        fingerprint=fingerprint,
        predicted_losses=losses,
        lost_files=lost_files,
        lost_commits=lost_commits,
        affected_refs=affected_refs,
        summary=summary,
        safer_alternatives=[
            "git stash push -u  # save working tree & untracked changes first",
            f"git reset --mixed {target}  # move HEAD without discarding working-tree edits",
            f"git reset --soft {target}  # move HEAD while keeping staged changes",
        ],
        warnings=warnings,
        notes=notes,
    )
