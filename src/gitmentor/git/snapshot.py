from dataclasses import dataclass, asdict
from typing import Dict, List, Any
from gitmentor.git.analyzer import (
    get_repo,
    inspect_head_objects,
    get_reflog_entries,
    get_packfile_info,
    get_operation_states,
    get_diff_summary,
    get_ahead_behind,
    get_local_base_branch,
)


@dataclass
class RepositorySnapshot:
    """Encapsulates the entire state of a Git repository at a single point in time."""
    repo_path: str
    branch: str
    working_tree_clean: bool
    remote_relationship: Dict[str, Any]
    local_base_branch: str | None
    operations_state: Dict[str, Any]
    diffs: Dict[str, Any]
    head_objects: Dict[str, Any]
    packfiles_and_storage: Dict[str, Any]
    reflog: List[str]

    def to_dict(self) -> Dict[str, Any]:
        """Converts snapshot to a dictionary."""
        return asdict(self)


def get_repository_snapshot(target_path: str = ".", reflog_count: int = 5) -> RepositorySnapshot:
    """Factory function to build a clean, deduplicated RepositorySnapshot object."""
    repo = get_repo(target_path)
    branch_name = "DETACHED" if repo.head.is_detached else repo.active_branch.name
    is_clean = not repo.is_dirty(index=True, working_tree=True, untracked_files=True)

    return RepositorySnapshot(
        repo_path=repo.working_dir,
        branch=branch_name,
        working_tree_clean=is_clean,
        remote_relationship=get_ahead_behind(repo),
        local_base_branch=get_local_base_branch(repo),
        operations_state=get_operation_states(repo),
        diffs=get_diff_summary(repo),
        head_objects=inspect_head_objects(repo),
        packfiles_and_storage=get_packfile_info(repo),
        reflog=get_reflog_entries(repo, max_entries=reflog_count),
    )
