"""Deterministic blast-radius simulator using native Git plumbing and dry-runs."""

from __future__ import annotations

import hashlib
import os
import subprocess
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

import git

from gitmentor.git.analyzer import get_repo
from gitmentor.safety.models import (
    ParsedGitCommand,
    PredictedLoss,
    RecoveryClass,
    RiskLevel,
    SimulationReport,
    StateFingerprint,
)
from gitmentor.safety.parser import parse_git_command


def _run_git(
    repo_root: str, args: Sequence[str], check: bool = False
) -> subprocess.CompletedProcess[str]:
    """Run a read-only Git plumbing or dry-run subprocess in repo_root."""
    return subprocess.run(
        ["git", *args],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=check,
    )


def compute_state_fingerprint(repo_path: str) -> StateFingerprint:
    """Compute a deterministic fingerprint of HEAD, index tree, and working tree status.

    Combines:
    - HEAD OID (`git rev-parse HEAD`, or `"UNBORN"` on an empty repo)
    - Index tree OID (`git write-tree`, falling back to SHA-256 of `git ls-files --stage`
      when the index has unresolved merge conflicts)
    - SHA-256 of `git status --porcelain`
    """
    repo = get_repo(repo_path)
    repo_root = str(Path(repo.working_dir).resolve())

    head_proc = _run_git(repo_root, ["rev-parse", "--verify", "HEAD"])
    head_oid = head_proc.stdout.strip() if head_proc.returncode == 0 else "UNBORN"

    tree_proc = _run_git(repo_root, ["write-tree"])
    if tree_proc.returncode == 0 and tree_proc.stdout.strip():
        index_tree_oid = tree_proc.stdout.strip()
    else:
        stage_proc = _run_git(repo_root, ["ls-files", "--stage"])
        index_tree_oid = hashlib.sha256(stage_proc.stdout.encode("utf-8")).hexdigest()

    status_proc = _run_git(repo_root, ["status", "--porcelain"])
    status_hash = hashlib.sha256(status_proc.stdout.encode("utf-8")).hexdigest()

    combined = f"{head_oid}\n{index_tree_oid}\n{status_hash}".encode("utf-8")
    digest = hashlib.sha256(combined).hexdigest()

    return StateFingerprint(
        head_oid=head_oid,
        index_tree_oid=index_tree_oid,
        status_hash=status_hash,
        digest=digest,
    )


def _get_modified_files(repo_root: str) -> Tuple[List[str], List[str]]:
    """Return (unstaged_modified_files, staged_files) via git diff."""
    unstaged_proc = _run_git(repo_root, ["diff", "--name-only"])
    unstaged = [
        line.strip()
        for line in unstaged_proc.stdout.splitlines()
        if line.strip()
    ]

    staged_proc = _run_git(repo_root, ["diff", "--cached", "--name-only"])
    staged = [
        line.strip()
        for line in staged_proc.stdout.splitlines()
        if line.strip()
    ]
    return unstaged, staged


def _rev_list_commits(repo_root: str, rev_args: Sequence[str]) -> List[Tuple[str, str]]:
    """Return list of (full_sha, subject) from git rev-list."""
    proc = _run_git(repo_root, ["rev-list", "--format=%H%x00%s", *rev_args])
    if proc.returncode != 0:
        return []

    commits: List[Tuple[str, str]] = []
    for line in proc.stdout.splitlines():
        if line.startswith("commit "):
            continue
        if "\x00" in line:
            sha, subject = line.split("\x00", 1)
            commits.append((sha.strip(), subject.strip()))
    return commits


def _dedupe_preserve_order(items: Sequence[str]) -> List[str]:
    seen: set[str] = set()
    out: List[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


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
