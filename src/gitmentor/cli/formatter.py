"""Plain-text terminal formatter for the Git Mentor doctor report."""

import sys


def render_doctor_report(snapshot: dict) -> None:
    """Renders a plain-text repository health report to stdout."""
    import os
    repo_path = os.path.basename(snapshot.get("repo_path", "Unknown"))
    branch    = snapshot.get("branch", "Unknown")
    clean     = snapshot.get("working_tree_clean", False)

    ops       = snapshot.get("operations_state", {})
    merge_ip  = ops.get("merge_in_progress", False)
    rebase_ip = ops.get("rebase_in_progress", False)
    cherry_ip = ops.get("cherry_pick_in_progress", False)
    conflicts = ops.get("conflicts", [])

    diffs     = snapshot.get("diffs", {})
    staged    = diffs.get("staged_files", [])
    unstaged  = diffs.get("unstaged_modified_files", [])
    untracked = diffs.get("untracked_files", [])

    remote    = snapshot.get("remote_relationship", {})
    tracking  = remote.get("tracking_branch")
    ahead     = remote.get("ahead", 0)
    behind    = remote.get("behind", 0)
    
    local_base = snapshot.get("local_base_branch")

    reflog    = snapshot.get("reflog", [])

    # --- Status label ---
    if merge_ip or rebase_ip or conflicts:
        status = "Action Required (conflict / active operation)"
    elif clean:
        status = "Clean"
    else:
        status = "Modified"

    # --- Header ---
    print("=" * 60)
    print("  Git Mentor  -  Doctor Report")
    print("=" * 60)
    print(f"  Repository : {repo_path}")
    print(f"  Branch     : {branch}")
    print(f"  Status     : {status}")
    print()

    # --- Working Tree ---
    print("--- Working Tree ---")
    if staged:
        print(f"  Staged ({len(staged)}):")
        for f in staged:
            print(f"    + {f}")
    else:
        print("  No staged changes")

    if unstaged:
        print(f"  Unstaged ({len(unstaged)}):")
        for f in unstaged:
            print(f"    M {f}")
    else:
        print("  No unstaged modifications")

    if untracked:
        print(f"  Untracked ({len(untracked)}):")
        for f in untracked:
            print(f"    ? {f}")
    print()

    # --- Operations & Remote ---
    print("--- Operations & Remote ---")
    if merge_ip:
        print("  ! Merge in progress")
    if rebase_ip:
        print("  ! Rebase in progress")
    if cherry_ip:
        print("  ! Cherry-pick in progress")
    if conflicts:
        print(f"  ! Conflicts ({len(conflicts)}):")
        for c in conflicts:
            print(f"      {c}")
    if not (merge_ip or rebase_ip or cherry_ip or conflicts):
        print("  No active operations or conflicts")

    if local_base:
        print(f"  Base Branch: {local_base}")
    else:
        print("  Base Branch: (none / root)")

    if tracking:
        print(f"  Tracking   : {tracking}")
        print(f"  Ahead      : {ahead}")
        print(f"  Behind     : {behind}")
    else:
        print("  Tracking   : (no remote set)")
    print()

    # --- Reflog ---
    if reflog:
        print("--- Recent Reflog ---")
        for entry in reflog[:4]:
            print(f"  {entry}")
        print()

    # --- Recommendations ---
    recommendations = []
    if conflicts:
        recommendations.append("Resolve merge conflicts before committing or continuing.")
    if merge_ip:
        recommendations.append("Merge active - use 'git merge --continue' or 'git merge --abort'.")
    if rebase_ip:
        recommendations.append("Rebase active - use 'git rebase --continue' or 'git rebase --abort'.")
    if behind > 0:
        recommendations.append(f"Behind remote by {behind} commit(s). Consider pulling.")
    if ahead > 0:
        recommendations.append(f"{ahead} local commit(s) ready to push.")

    if recommendations:
        print("--- Recommendations ---")
        for r in recommendations:
            print(f"  * {r}")
        print()
    else:
        print("Repository is healthy and operating normally.")

    print("=" * 60)
