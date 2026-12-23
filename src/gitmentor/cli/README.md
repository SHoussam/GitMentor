# CLI & Shell Hooks (`src/gitmentor/cli/`)

Defines the user-facing `gitr` CLI, developer-only `gitrp` low-level commands, Rich terminal renderers, and the opt-in `bash`/`zsh` failure-capture hook.

## Modules

| File | Responsibility |
| :--- | :--- |
| `commands.py` | Public Typer app (`gitr` / `gitmentor`): `doctor` (alias `doc`), `init`, `_record-failure` (hidden), `why`, `explain`, `simulate`, `run`, `undo`, `ask`, `config` |
| `low_level_commands.py` | Developer-mode Typer app (`gitrp`): `snapshot`, `objects`, `remote`, `operations`, `reflog`, `packfiles`, `diffs` |
| `formatter.py` | Rich renderers for `doctor` (`render_doctor_report`) and `simulate` (`render_simulation_report`) |
| `hooks.py` | Shell hook generator (`generate_hook`) and atomic failure recorder (`record_failure`, `load_last_error`) |

## Zero-Overhead Shell Hook Design (`hooks.py`)

- `gitr init bash` or `gitr init zsh` outputs a `git()` wrapper function.
- **Happy path (exit code 0):** Runs `command git "$@"` and returns immediately — **no Python process is spawned**.
- **Failure path (non-zero exit):** Invokes hidden `gitr _record-failure` to atomically write (`tmp` + `os.replace`) `{command, exit_code, stderr (capped 16 KB), cwd, repo, timestamp}` to `$XDG_STATE_HOME/gitmentor/last_error.json` (default `~/.local/state/gitmentor/last_error.json`).
- `gitr why` filters `last_error.json` by resolved repository root so failures from one repo never leak into another.
