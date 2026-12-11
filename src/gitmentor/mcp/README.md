# Read-Only MCP & JSON Contracts (`src/gitmentor/mcp/`)

Exposes GitMentor's deterministic diagnostics, failure diagnosis, and blast-radius simulation as strictly read-only JSON functions for external coding agents (Claude Code, Copilot CLI, MCP hosts) and automation scripts.

## Adapter API (`tools.py`)

- `gitr_doctor(repo_path=".", reflog_count=5) -> dict` — matches `gitr doctor --json`
- `gitr_why(repo_path=".") -> dict` — matches `gitr why --json` (includes `last_failure`)
- `gitr_simulate(command, repo_path=".") -> dict` — matches `gitr simulate "<cmd>" --json`
- `TOOL_DEFINITIONS` — MCP-ready tool descriptors with `"read_only": True` and JSON Schema `input_schema`

Invalid repositories or malformed commands return `{"error": "..."}` instead of raising unhandled exceptions.

## Stable `--json` Schemas

Enforced by [`tests/test_json_contracts.py`](../../../tests/test_json_contracts.py):

### `gitr doctor --json`
```json
{
  "repo_path": "/abs/path/to/repo",
  "branch": "main",
  "working_tree_clean": true,
  "remote_relationship": { "tracking_branch": "origin/main", "ahead": 0, "behind": 0 },
  "operations_state": { "merge_in_progress": false, "rebase_in_progress": false, "conflicts": [] },
  "diffs": { "staged_files": [], "unstaged_modified_files": [], "untracked_files": [] },
  "state": "Clean | Modified | Attention Needed | Blocked",
  "severity_counts": { "critical": 0, "high": 0, "warning": 0, "info": 0 },
  "diagnostics": [],
  "checks": [],
  "recommendations": [],
  "next_steps": [],
  "execution_time_ms": 4.2,
  "summary": "8/8 checks passed"
}
```

### `gitr why --json`
```json
{
  "state": "Clean | Modified | Attention Needed | Blocked",
  "severity_counts": { "critical": 0, "high": 0, "warning": 0, "info": 0 },
  "checks": [],
  "diagnostics": [],
  "recommendations": [],
  "next_steps": [],
  "execution_time_ms": 3.1,
  "summary": "8/8 checks passed",
  "last_failure": {
    "matched": true,
    "rule": { "rule_id": "push_non_fast_forward", "title": "...", "explanation": "...", "fix": "...", "next_step": "..." },
    "stderr": "...",
    "repository_facts": { "branch": "main", "working_tree_clean": true, "ahead": 0, "behind": 0 },
    "command": "git push",
    "exit_code": 1,
    "timestamp": "2026-12-07T20:00:00Z"
  }
}
```
> `last_failure` is `null` when no failed Git command has been captured for the current repository.

### `gitr simulate "<cmd>" --json`
```json
{
  "repo_path": "/abs/path/to/repo",
  "command": "git reset --hard HEAD~1",
  "verb": "reset",
  "is_destructive": true,
  "risk_level": "safe | low | medium | high | critical",
  "fingerprint": {
    "head_oid": "<40-char-sha>",
    "index_tree_oid": "<tree-oid-or-hash>",
    "status_hash": "<sha256>",
    "digest": "<sha256>"
  },
  "predicted_losses": [
    {
      "kind": "modified_file | staged_file | untracked_file | unreachable_commit | remote_commit_overwritten | orphaned_commit | stash_entry | stash_file",
      "target": "path/or/sha",
      "recovery": "irreversible | recoverable_via_reflog",
      "detail": "..."
    }
  ],
  "lost_files": ["app.py"],
  "lost_commits": ["<40-char-sha>"],
  "affected_refs": ["refs/heads/main"],
  "irreversible_count": 1,
  "reflog_recoverable_count": 1,
  "summary": "...",
  "safer_alternatives": [],
  "warnings": [],
  "notes": []
}
```

> **Additive AI keys:** Passing `--ai` to `why` or `simulate` appends `"ai_narration"`; `explain --json` and `ask --json` include `"ai_response"`. Deterministic consumers continue working unchanged.
