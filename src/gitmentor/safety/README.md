# Safety Engine (`src/gitmentor/safety/`)

The deterministic core of GitMentor: parses destructive Git commands, computes exact pre-execution blast radius via read-only Git plumbing and native dry-runs, enforces TOCTOU state-fingerprint verification before execution, and manages expiring side-channel backup refs for one-command `gitr undo`.

## Modules

| File | Responsibility |
| :--- | :--- |
| `models.py` | Dataclasses & enums: `RecoveryClass` (`irreversible` / `recoverable_via_reflog`), `RiskLevel`, `StateFingerprint`, `PredictedLoss`, `ParsedGitCommand`, `SimulationReport` |
| `parser.py` | Tokenizes commands (`shlex.split`), strips global Git options, expands combined short flags (`-fdx`), separates `--` pathspecs, classifies the 6 destructive verb families |
| `simulator/` | Package: pure read-only `simulate_command()` (dispatcher) and `compute_state_fingerprint()`, split into per-verb modules (`reset.py`, `clean.py`, `push.py`, `branch.py`, `stash.py`, `checkout.py`) with shared plumbing helpers in `common.py` — public names re-exported from `simulator/__init__.py` |
| `backup.py` | Expiring backup ref management (`create_backup`, `list_backups`, `restore_backup`, `prune_backups`) |
| `executor.py` | `execute_safe_command()` with TOCTOU fingerprint check (`TOCTOUError`, exit code 2) |

## Git Plumbing & Dry-Run Commands Used

### Read-Only Simulation & Fingerprinting (`simulator/`)

| Command | Role |
| :--- | :--- |
| `git rev-parse --verify <ref>` | Resolves `HEAD` or target revisions (e.g., `HEAD~2`) to 40-char commit SHAs |
| `git rev-list <target>..HEAD` | Lists exact commits detached by `git reset --hard <target>` |
| `git rev-list refs/heads/<b> --not --exclude=refs/heads/<b> --all` | Lists commits reachable *only* from `<b>` orphaned by `git branch -D` |
| `git diff --name-only` / `git diff --cached --name-only` | Lists unstaged and staged files discarded by `reset --hard`, `checkout -f`, or `restore` |
| `git clean -n [flags]` | Native Git dry-run computing untracked/ignored files and directories without deleting anything |
| `git push --dry-run --porcelain` + `git ls-remote` | Resolves remote branch OIDs and lists remote commits overwritten by `git push --force` |
| `git stash show --include-untracked --name-only` | Inspects files inside stash entries before `stash drop` / `stash clear` |
| `git write-tree` (fallback: `git ls-files --stage`) + `git status --porcelain` | Computes the SHA-256 **state fingerprint** checked before `gitr run` |

### Zero-Mutation Side-Channel Backups (`backup.py`)

Backups are stored under three ref namespaces with a **7-day default TTL** (`DEFAULT_BACKUP_TTL_DAYS = 7.0`) so `git gc` is never permanently blocked:

| Ref Namespace | Mechanism |
| :--- | :--- |
| `refs/gitr/backup/<ts>-<slug>` | Stores pre-command `HEAD` commit |
| `refs/gitr/backup-worktree/<id>` | Uses non-destructive `git stash create` to snapshot tracked/staged edits into `.git/objects/` without modifying the working tree or `git stash list` |
| `refs/gitr/backup-untracked/<id>` | Uses a temporary `GIT_INDEX_FILE` with `git update-index --add` → `git write-tree` → `git commit-tree` to commit untracked files without touching `.git/index` |

Restoration (`gitr undo --apply <id>`) resets `HEAD`, reapplies the worktree stash with `--index`, and extracts untracked blobs via `git ls-tree -r -z` and `git cat-file blob`.
