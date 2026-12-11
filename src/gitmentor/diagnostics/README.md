# Diagnostics & Error Rules (`src/gitmentor/diagnostics/`)

Pluggable repository health checks, severity-based state classification, and the deterministic failed-command rule engine behind `gitr doctor` and `gitr why`.

## Modules

| File | Responsibility |
| :--- | :--- |
| `checks.py` | `BaseDiagnosticCheck`, `CheckStatus`, `Diagnostic`, `CheckResult`, and `CheckRegistry` for registering checks without editing core code |
| `engine.py` | `DiagnosticReport`, `SEVERITY_LEVELS`, `calculate_severity_counts()`, `classify_state()`, `normalize_severity()`, and `run_diagnostics()` |
| `error_rules.py` | 18 canonical `ErrorRule` regex matchers (`match_error()`, `explain_failure()`) combining captured `stderr` with live `RepositorySnapshot` facts |

## Severity Taxonomy & State Classification

GitMentor intentionally avoids a 0–100 scalar "health score" so normal mid-edit work is never penalized as a defect:

| Severity | Examples |
| :--- | :--- |
| `critical` | `INVALID_REPO`, `CONFLICTS_PRESENT` |
| `high` | `MERGE_IN_PROGRESS`, `REBASE_IN_PROGRESS`, `DETACHED_HEAD` |
| `warning` | `MISSING_TRACKING_BRANCH`, `REMOTE_BEHIND` |
| `info` | `WORKING_TREE_DIRTY`, `REMOTE_AHEAD` (ordinary development work) |

**State priority:** `Blocked` (any `critical`) › `Attention Needed` (detached `HEAD` / no tracking / behind remote) › `Modified` (dirty working tree) › `Clean`.

## Canonical Error Rules (`error_rules.py`)

Matches 18 common Git errors (`re.IGNORECASE`, first match wins): non-fast-forward push, detached `HEAD`, merge conflicts, untracked/local-changes overwrite, divergent branches, missing upstream, rebase in progress, cannot lock ref, nothing to commit, SSH `publickey`, `index.lock`, unknown revision, missing path, not a git repository, editor failure, identity not configured, and file in use.
