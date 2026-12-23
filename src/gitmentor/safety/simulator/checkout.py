"""Blast-radius simulation for `git checkout -f`, `git restore`, dirty `git switch`."""

from __future__ import annotations

from typing import List, Sequence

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
    _run_git,
)


def _match_pathspecs(files: Sequence[str], specs: Sequence[str]) -> List[str]:
    """Filter repo-relative file paths matching one or more user pathspecs."""
    if not specs or any(s in (".", "./", "") for s in specs):
        return list(files)

    normalized_specs = [s.rstrip("/").removeprefix("./") for s in specs]
    matched: List[str] = []
    for fpath in files:
        norm = fpath.removeprefix("./")
        for spec in normalized_specs:
            if norm == spec or norm.startswith(spec + "/"):
                matched.append(fpath)
                break
    return matched


def _simulate_checkout_overwrite(
    repo_root: str, parsed: ParsedGitCommand, fingerprint: StateFingerprint
) -> SimulationReport:
    losses: List[PredictedLoss] = []
    lost_files: List[str] = []
    affected_refs: List[str] = []
    warnings: List[str] = []
    notes: List[str] = []

    unstaged, staged = _get_modified_files(repo_root)
    is_force = parsed.has_flag("-f", "--force", "--discard-changes")

    if parsed.verb == "restore":
        source_vals = parsed.flag_values.get("-s", []) + parsed.flag_values.get("--source", [])
        targets = [*parsed.positionals, *parsed.pathspecs]
        if not targets:
            warnings.append("No pathspec provided to git restore.")
            overwritten = []
        else:
            overwritten = _match_pathspecs(unstaged, targets)
            if source_vals:
                overwritten = _dedupe_preserve_order(
                    [*overwritten, *_match_pathspecs(staged, targets)]
                )
        for path in overwritten:
            losses.append(
                PredictedLoss(
                    kind="modified_file",
                    target=path,
                    recovery=RecoveryClass.IRREVERSIBLE.value,
                    detail="Uncommitted working-tree edits will be overwritten by git restore.",
                )
            )
            lost_files.append(path)

    elif parsed.verb == "checkout":
        if is_force:
            for path in _dedupe_preserve_order([*unstaged, *staged]):
                losses.append(
                    PredictedLoss(
                        kind="modified_file",
                        target=path,
                        recovery=RecoveryClass.IRREVERSIBLE.value,
                        detail="Local modifications will be forcibly discarded by git checkout -f.",
                    )
                )
                lost_files.append(path)
            if parsed.positionals:
                affected_refs.append(parsed.positionals[0])
        else:
            # Determine if pathspecs or file paths are being restored vs branch switch.
            explicit_paths = list(parsed.pathspecs)
            if not explicit_paths and parsed.positionals:
                # Check if first positional is a ref/branch or a path.
                first = parsed.positionals[0]
                is_ref = (
                    _run_git(repo_root, ["rev-parse", "--verify", f"{first}^{{commit}}"]).returncode
                    == 0
                )
                if is_ref:
                    affected_refs.append(first)
                    if len(parsed.positionals) > 1:
                        explicit_paths = parsed.positionals[1:]
                else:
                    explicit_paths = parsed.positionals

            if explicit_paths:
                candidates = _dedupe_preserve_order([*unstaged, *staged])
                for path in _match_pathspecs(candidates, explicit_paths):
                    losses.append(
                        PredictedLoss(
                            kind="modified_file",
                            target=path,
                            recovery=RecoveryClass.IRREVERSIBLE.value,
                            detail="Local modifications will be overwritten by git checkout.",
                        )
                    )
                    lost_files.append(path)
            elif affected_refs:
                # Dirty branch checkout without -f: check files differing between HEAD and target.
                target_ref = affected_refs[0]
                diff_proc = _run_git(repo_root, ["diff", "--name-only", "HEAD", target_ref])
                changed_in_target = set(
                    line.strip() for line in diff_proc.stdout.splitlines() if line.strip()
                )
                dirty_overlap = [
                    p for p in _dedupe_preserve_order([*unstaged, *staged])
                    if p in changed_in_target
                ]
                for path in dirty_overlap:
                    losses.append(
                        PredictedLoss(
                            kind="modified_file",
                            target=path,
                            recovery=RecoveryClass.IRREVERSIBLE.value,
                            detail=f"Dirty tracked file conflicts with '{target_ref}' and blocks or risks overwrite.",
                        )
                    )
                    lost_files.append(path)

    elif parsed.verb == "switch":
        target_branch = parsed.positionals[0] if parsed.positionals else None
        if target_branch:
            affected_refs.append(target_branch)

        if is_force:
            for path in _dedupe_preserve_order([*unstaged, *staged]):
                losses.append(
                    PredictedLoss(
                        kind="modified_file",
                        target=path,
                        recovery=RecoveryClass.IRREVERSIBLE.value,
                        detail="Local modifications will be discarded by git switch --discard-changes / -f.",
                    )
                )
                lost_files.append(path)
        elif target_branch:
            verify = _run_git(repo_root, ["rev-parse", "--verify", f"{target_branch}^{{commit}}"])
            if verify.returncode == 0:
                diff_proc = _run_git(repo_root, ["diff", "--name-only", "HEAD", target_branch])
                changed_in_target = set(
                    line.strip() for line in diff_proc.stdout.splitlines() if line.strip()
                )
                for path in _dedupe_preserve_order([*unstaged, *staged]):
                    if path in changed_in_target:
                        losses.append(
                            PredictedLoss(
                                kind="modified_file",
                                target=path,
                                recovery=RecoveryClass.IRREVERSIBLE.value,
                                detail=f"Dirty file conflicts with target branch '{target_branch}'.",
                            )
                        )
                        lost_files.append(path)

    lost_files = _dedupe_preserve_order(lost_files)
    is_destructive = bool(lost_files) or is_force

    if lost_files:
        risk = RiskLevel.CRITICAL.value
    elif is_force:
        risk = RiskLevel.LOW.value
        notes.append("Working tree is clean; force checkout/switch will not discard any local edits.")
    else:
        risk = RiskLevel.SAFE.value
        notes.append("No modified tracked files will be overwritten.")

    summary = (
        f"git {parsed.verb} will overwrite/discard {len(lost_files)} modified tracked file(s)."
        if lost_files
        else f"git {parsed.verb} is not predicted to overwrite any local modifications."
    )

    return SimulationReport(
        repo_path=repo_root,
        command=parsed.raw,
        verb=parsed.verb,
        is_destructive=is_destructive,
        risk_level=risk,
        fingerprint=fingerprint,
        predicted_losses=losses,
        lost_files=lost_files,
        lost_commits=[],
        affected_refs=affected_refs,
        summary=summary,
        safer_alternatives=[
            "git stash push  # save uncommitted changes before switching or restoring",
            "git diff  # review uncommitted edits before discarding",
        ],
        warnings=warnings,
        notes=notes,
    )
