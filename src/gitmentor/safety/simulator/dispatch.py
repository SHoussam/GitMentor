"""Dispatcher: map a parsed Git command to its per-verb simulator."""

from __future__ import annotations

from pathlib import Path

from gitmentor.git.analyzer import get_repo
from gitmentor.safety.models import RiskLevel, SimulationReport
from gitmentor.safety.parser import parse_git_command
from gitmentor.safety.simulator.branch import _simulate_branch_delete
from gitmentor.safety.simulator.checkout import _simulate_checkout_overwrite
from gitmentor.safety.simulator.clean import _simulate_clean
from gitmentor.safety.simulator.fingerprint import compute_state_fingerprint
from gitmentor.safety.simulator.push import _simulate_push_force
from gitmentor.safety.simulator.reset import _simulate_reset_hard
from gitmentor.safety.simulator.stash import _simulate_stash_drop


def simulate_command(repo_path: str, command: str) -> SimulationReport:
    """Compute a deterministic pre-execution blast-radius report for a Git command.

    Pure and read-only: never modifies the working tree, index, or refs.
    """
    repo = get_repo(repo_path)
    repo_root = str(Path(repo.working_dir).resolve())

    parsed = parse_git_command(command)
    fingerprint = compute_state_fingerprint(repo_root)

    category = parsed.destructive_category
    if category == "reset_hard":
        return _simulate_reset_hard(repo_root, parsed, fingerprint)
    if category == "clean":
        return _simulate_clean(repo_root, parsed, fingerprint)
    if category == "push_force":
        return _simulate_push_force(repo_root, parsed, fingerprint)
    if category == "branch_delete":
        return _simulate_branch_delete(repo_root, parsed, fingerprint)
    if category == "stash_drop":
        return _simulate_stash_drop(repo_root, parsed, fingerprint)
    if category == "checkout_overwrite":
        return _simulate_checkout_overwrite(repo_root, parsed, fingerprint)

    return SimulationReport(
        repo_path=repo_root,
        command=parsed.raw,
        verb=parsed.verb,
        is_destructive=False,
        risk_level=RiskLevel.SAFE.value,
        fingerprint=fingerprint,
        predicted_losses=[],
        lost_files=[],
        lost_commits=[],
        affected_refs=[],
        summary=f"git {parsed.verb} is not classified as a destructive operation; no data loss predicted.",
        safer_alternatives=[],
        warnings=[],
        notes=[],
    )
