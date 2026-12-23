"""Blast-radius simulation for `git push --force` / `--force-with-lease`."""

from __future__ import annotations

from typing import List, Optional, Tuple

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


def _resolve_push_target(
    repo_root: str, parsed: ParsedGitCommand
) -> Tuple[str, str, str]:
    """Resolve (remote_name, local_ref, remote_branch) for a git push command."""
    branch_proc = _run_git(repo_root, ["symbolic-ref", "--short", "HEAD"])
    current_branch = branch_proc.stdout.strip() if branch_proc.returncode == 0 else "HEAD"

    remote = parsed.positionals[0] if len(parsed.positionals) >= 1 else ""
    refspec = parsed.positionals[1] if len(parsed.positionals) >= 2 else ""

    if not remote:
        cfg_proc = _run_git(repo_root, ["config", f"branch.{current_branch}.remote"])
        remote = cfg_proc.stdout.strip() if cfg_proc.returncode == 0 and cfg_proc.stdout.strip() else "origin"

    local_ref = current_branch
    remote_branch = current_branch
    if refspec:
        cleaned = refspec.lstrip("+")
        if ":" in cleaned:
            src, dst = cleaned.split(":", 1)
            local_ref = src or ""
            remote_branch = dst.removeprefix("refs/heads/")
        else:
            local_ref = cleaned
            remote_branch = cleaned.removeprefix("refs/heads/")
    else:
        merge_proc = _run_git(repo_root, ["config", f"branch.{current_branch}.merge"])
        if merge_proc.returncode == 0 and merge_proc.stdout.strip():
            remote_branch = merge_proc.stdout.strip().removeprefix("refs/heads/")

    return remote, local_ref, remote_branch


def _simulate_push_force(
    repo_root: str, parsed: ParsedGitCommand, fingerprint: StateFingerprint
) -> SimulationReport:
    remote, local_ref, remote_branch = _resolve_push_target(repo_root, parsed)
    losses: List[PredictedLoss] = []
    lost_commits: List[str] = []
    affected_refs: List[str] = [f"{remote}/{remote_branch}"]
    warnings: List[str] = []
    notes: List[str] = []

    # Run native `git push --dry-run --porcelain` with user args.
    dry_args: List[str] = ["push", "--dry-run", "--porcelain"]
    for tok in parsed.argv[2:]:
        if tok not in ("--dry-run", "-n", "--porcelain"):
            dry_args.append(tok)

    dry_proc = _run_git(repo_root, dry_args)
    porcelain_forced = False
    porcelain_deleted = False

    if dry_proc.returncode == 0:
        for line in dry_proc.stdout.splitlines():
            if not line or line.startswith("To ") or line == "Done":
                continue
            parts = line.split("\t")
            if len(parts) >= 3:
                flag = parts[0].strip()
                if flag == "+":
                    porcelain_forced = True
                elif flag == "-":
                    porcelain_deleted = True
    else:
        err_msg = dry_proc.stderr.strip()
        if err_msg:
            warnings.append(f"Dry-run push reported: {err_msg.splitlines()[0]}")

    # Resolve live remote OID (works for local bare remotes & reachable remotes),
    # falling back to local remote-tracking ref.
    remote_oid: Optional[str] = None
    ls_proc = _run_git(repo_root, ["ls-remote", remote, f"refs/heads/{remote_branch}"])
    if ls_proc.returncode == 0 and ls_proc.stdout.strip():
        remote_oid = ls_proc.stdout.strip().splitlines()[0].split()[0]
    else:
        track_proc = _run_git(
            repo_root, ["rev-parse", "--verify", f"refs/remotes/{remote}/{remote_branch}"]
        )
        if track_proc.returncode == 0 and track_proc.stdout.strip():
            remote_oid = track_proc.stdout.strip()

    local_oid: Optional[str] = None
    if local_ref:
        local_proc = _run_git(repo_root, ["rev-parse", "--verify", f"{local_ref}^{{commit}}"])
        if local_proc.returncode == 0:
            local_oid = local_proc.stdout.strip()

    if remote_oid:
        # Check if remote_oid exists in our local object store; if not, check tracking ref.
        has_obj = _run_git(repo_root, ["cat-file", "-e", f"{remote_oid}^{{commit}}"]).returncode == 0
        if not has_obj:
            track_proc = _run_git(
                repo_root, ["rev-parse", "--verify", f"refs/remotes/{remote}/{remote_branch}"]
            )
            if track_proc.returncode == 0 and track_proc.stdout.strip():
                remote_oid = track_proc.stdout.strip()
                has_obj = True
                warnings.append(
                    f"Remote '{remote}/{remote_branch}' has commits not yet fetched locally; "
                    f"run 'git fetch {remote}' for exact commit listing."
                )
            else:
                # Even without local objects, record the remote tip OID as overwritten.
                losses.append(
                    PredictedLoss(
                        kind="remote_commit_overwritten",
                        target=remote_oid,
                        recovery=RecoveryClass.RECOVERABLE_VIA_REFLOG.value,
                        detail=f"Unfetched remote tip on {remote}/{remote_branch} will be overwritten.",
                    )
                )
                lost_commits.append(remote_oid)

        if has_obj:
            if porcelain_deleted or parsed.has_flag("-d", "--delete") or not local_oid:
                overwritten = _rev_list_commits(repo_root, [remote_oid])
            else:
                overwritten = _rev_list_commits(repo_root, [f"{local_oid}..{remote_oid}"])

            for sha, subject in overwritten:
                losses.append(
                    PredictedLoss(
                        kind="remote_commit_overwritten",
                        target=sha,
                        recovery=RecoveryClass.RECOVERABLE_VIA_REFLOG.value,
                        detail=f"Remote commit on {remote}/{remote_branch}: {subject}",
                    )
                )
                lost_commits.append(sha)

    lost_commits = _dedupe_preserve_order(lost_commits)

    if lost_commits or porcelain_forced or porcelain_deleted:
        risk = RiskLevel.CRITICAL.value if not parsed.has_flag("--force-with-lease") else RiskLevel.HIGH.value
    else:
        risk = RiskLevel.LOW.value
        notes.append(f"No remote commits on {remote}/{remote_branch} would be overwritten.")

    summary = (
        f"Force push to {remote}/{remote_branch} will overwrite "
        f"{len(lost_commits)} remote commit(s) and rewrite shared history."
    )

    alternatives = []
    if not parsed.has_flag("--force-with-lease"):
        alternatives.append(
            f"git push --force-with-lease {remote} {remote_branch}  # refuses if remote moved unexpectedly"
        )
    alternatives.append(
        f"git pull --rebase {remote} {remote_branch} && git push  # integrate remote commits without rewriting"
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
        safer_alternatives=alternatives,
        warnings=warnings,
        notes=notes,
    )
