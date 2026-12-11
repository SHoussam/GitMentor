# Git Inspection Layer (`src/gitmentor/git/`)

Reads live repository metadata via `GitPython` and assembles a single structured `RepositorySnapshot` dataclass shared across diagnostics, CLI renderers, and AI context projection.

## Modules

| File | Responsibility |
| :--- | :--- |
| `analyzer.py` | Low-level `GitPython` helpers (`get_repo`, `get_ahead_behind`, `get_local_base_branch`, `get_operation_states`, `get_diff_summary`, `inspect_head_objects`, `get_reflog_entries`, `get_packfile_info`) |
| `snapshot.py` | `RepositorySnapshot` dataclass and `get_repository_snapshot(target_path, reflog_count=5)` factory |
| `gitr.py` | Full repository schema builder used by low-level inspection commands |

## `RepositorySnapshot` Fields

- `repo_path`, `branch` (`"DETACHED"` when detached), `working_tree_clean`
- `remote_relationship` (`tracking_branch`, `ahead`, `behind`) and `local_base_branch`
- `operations_state` (`merge_in_progress`, `rebase_in_progress`, `cherry_pick_in_progress`, `conflicts`)
- `diffs` (`staged_files`, `unstaged_modified_files`, `untracked_files`)
- `head_objects`, `packfiles_and_storage`, `reflog` *(note: `head_objects` and `packfiles_and_storage` are defensively stripped before any LLM call by `ai/prompt.py`)*
