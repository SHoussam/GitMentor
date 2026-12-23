"""Blast-radius simulation for `git clean -fd` / `git clean -fdx`."""

from __future__ import annotations

import os
from pathlib import Path
from typing import List

from gitmentor.safety.models import (
    ParsedGitCommand,
    PredictedLoss,
    RecoveryClass,
    RiskLevel,
    SimulationReport,
    StateFingerprint,
)
from gitmentor.safety.simulator.common import _dedupe_preserve_order, _run_git


def _expand_clean_path(repo_root: str, rel_path: str) -> List[str]:
    """Expand a directory reported by `git clean -n` into all contained file paths."""
    cleaned = rel_path.rstrip("/")
    abs_path = Path(repo_root) / cleaned
    if abs_path.is_dir():
        files: List[str] = []
        for root, _dirs, filenames in os.walk(abs_path):
            for fname in sorted(filenames):
                full = Path(root) / fname
                files.append(full.relative_to(repo_root).as_posix())
        return files if files else [rel_path]
    return [cleaned]


def _simulate_clean(
    repo_root: str, parsed: ParsedGitCommand, fingerprint: StateFingerprint
) -> SimulationReport:
    # Build an exact dry-run command mirroring user flags.
    dry_args: List[str] = ["clean", "-n"]
    f_count = sum(1 for fl in parsed.flags if fl in ("-f", "--force"))
    for _ in range(max(1, f_count)):
        dry_args.append("-f")
    for fl in parsed.flags:
        if fl in ("-d", "-x", "-X", "-q", "--quiet"):
            dry_args.append(fl)
    for exc_key in ("-e", "--exclude"):
        for val in parsed.flag_values.get(exc_key, []):
            dry_args.extend(["-e", val])

    targets = [*parsed.positionals, *parsed.pathspecs]
    if targets:
        dry_args.append("--")
        dry_args.extend(targets)

    proc = _run_git(repo_root, dry_args)
    losses: List[PredictedLoss] = []
    lost_files: List[str] = []
    warnings: List[str] = []
    notes: List[str] = []

    if proc.returncode != 0:
        warnings.append(proc.stderr.strip() or "git clean dry-run returned an error.")

    include_ignored = parsed.has_flag("-x", "-X")
    kind = "ignored_file" if include_ignored else "untracked_file"

    for line in proc.stdout.splitlines():
        prefix = "Would remove "
        if line.startswith(prefix):
            raw_path = line[len(prefix) :].strip()
            expanded = _expand_clean_path(repo_root, raw_path)
            for item in expanded:
                losses.append(
                    PredictedLoss(
                        kind=kind,
                        target=item,
                        recovery=RecoveryClass.IRREVERSIBLE.value,
                        detail=f"Removed by git clean ({raw_path}). Untracked files are not in Git history.",
                    )
                )
                lost_files.append(item)

    lost_files = _dedupe_preserve_order(lost_files)
    risk = RiskLevel.CRITICAL.value if lost_files else RiskLevel.LOW.value
    if not lost_files:
        notes.append("No untracked files match the clean flags; nothing will be deleted.")

    summary = (
        f"git clean will permanently delete {len(lost_files)} untracked/ignored file(s) "
        f"from disk (cannot be recovered via Git reflog)."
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
        lost_commits=[],
        affected_refs=[],
        summary=summary,
        safer_alternatives=[
            "git clean -nd  # preview files without deleting",
            "git stash push -u  # move untracked files into a stash instead of deleting",
        ],
        warnings=warnings,
        notes=notes,
    )
