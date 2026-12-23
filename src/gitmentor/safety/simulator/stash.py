"""Blast-radius simulation for `git stash drop` / `git stash clear`."""

from __future__ import annotations

from typing import List, Tuple

from gitmentor.safety.models import (
    ParsedGitCommand,
    PredictedLoss,
    RecoveryClass,
    RiskLevel,
    SimulationReport,
    StateFingerprint,
)
from gitmentor.safety.simulator.common import _dedupe_preserve_order, _run_git


def _stash_files(repo_root: str, stash_ref: str) -> Tuple[List[str], str]:
    """Return (affected_files, stat_summary) for a stash entry."""
    names_proc = _run_git(
        repo_root, ["stash", "show", "--include-untracked", "--name-only", stash_ref]
    )
    if names_proc.returncode != 0:
        names_proc = _run_git(repo_root, ["stash", "show", "--name-only", stash_ref])

    files = [line.strip() for line in names_proc.stdout.splitlines() if line.strip()]

    stat_proc = _run_git(
        repo_root, ["stash", "show", "--include-untracked", "--stat", stash_ref]
    )
    if stat_proc.returncode != 0:
        stat_proc = _run_git(repo_root, ["stash", "show", "--stat", stash_ref])
    stat_summary = " | ".join(
        line.strip() for line in stat_proc.stdout.splitlines() if line.strip()
    )
    return files, stat_summary


def _simulate_stash_drop(
    repo_root: str, parsed: ParsedGitCommand, fingerprint: StateFingerprint
) -> SimulationReport:
    losses: List[PredictedLoss] = []
    lost_files: List[str] = []
    lost_commits: List[str] = []
    affected_refs: List[str] = []
    warnings: List[str] = []
    notes: List[str] = []

    entries: List[Tuple[str, str, str]] = []  # (stash_ref, sha, subject)
    if parsed.subcommand == "clear":
        list_proc = _run_git(repo_root, ["stash", "list", "--format=%gd%x00%H%x00%s"])
        for line in list_proc.stdout.splitlines():
            parts = line.split("\x00")
            if len(parts) == 3:
                entries.append((parts[0].strip(), parts[1].strip(), parts[2].strip()))
    else:
        target_ref = parsed.positionals[0] if parsed.positionals else "stash@{0}"
        verify = _run_git(repo_root, ["rev-parse", "--verify", target_ref])
        if verify.returncode != 0:
            warnings.append(f"Stash entry '{target_ref}' does not exist.")
        else:
            sha = verify.stdout.strip()
            subj_proc = _run_git(repo_root, ["log", "-1", "--format=%s", sha])
            entries.append((target_ref, sha, subj_proc.stdout.strip()))

    for stash_ref, sha, subject in entries:
        affected_refs.append(stash_ref)
        lost_commits.append(sha)
        files, stat_summary = _stash_files(repo_root, stash_ref)
        detail = f"{subject} ({stat_summary})" if stat_summary else subject
        losses.append(
            PredictedLoss(
                kind="stash_entry",
                target=stash_ref,
                recovery=RecoveryClass.IRREVERSIBLE.value,
                detail=detail,
            )
        )
        for fpath in files:
            losses.append(
                PredictedLoss(
                    kind="stash_file",
                    target=fpath,
                    recovery=RecoveryClass.IRREVERSIBLE.value,
                    detail=f"Stashed change in {stash_ref} will be dropped.",
                )
            )
            lost_files.append(fpath)

    lost_files = _dedupe_preserve_order(lost_files)
    lost_commits = _dedupe_preserve_order(lost_commits)

    risk = RiskLevel.HIGH.value if entries else RiskLevel.LOW.value
    if not entries:
        notes.append("No stash entries will be dropped.")

    summary = (
        f"git stash {parsed.subcommand} will permanently drop {len(entries)} stash entry(ies) "
        f"affecting {len(lost_files)} file(s)."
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
            "git stash show -p stash@{0}  # inspect diff before dropping",
            "git stash branch recover-stash stash@{0}  # turn stash into a real branch",
        ],
        warnings=warnings,
        notes=notes,
    )
