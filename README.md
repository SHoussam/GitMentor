<div align="center">

# Git Mentor (`gitr`)

**A terminal-first, open-source Git safety engine and failure translator**

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![License](https://img.shields.io/badge/License-MIT-green?style=for-the-badge)](LICENSE)
[![Status](https://img.shields.io/badge/Status-Alpha-orange?style=for-the-badge)]()
[![Tests](https://img.shields.io/badge/Tests-passing-brightgreen?style=for-the-badge&logo=pytest&logoColor=white)]()

*Know exactly what a Git command will destroy before you run it.*

</div>

---

## Why Git Mentor?

Git errors are cryptic, and destructive commands like `git reset --hard`, `git clean -fd`, or `git push --force` can wipe out hours of work in one keystroke.

**Git Mentor (`gitr`)** lives inside your terminal and works **100% offline by default**:
- **Inspects** your live repository without punishing normal uncommitted work (`gitr doctor`).
- **Explains** why your last Git command failed (`gitr why`).
- **Simulates** dangerous commands before you run them, listing the exact files and commits at risk (`gitr simulate`).
- **Protects** risky executions with an automatic, expiring backup and one-command recovery (`gitr run` / `gitr undo`).
- **Optionally narrates** verified facts in plain English using a local or cloud AI model (`--ai`, `gitr explain`, `gitr ask`).

> Want an interactive walkthrough? Open the public demo page at [`docs/index.html`](docs/index.html).

---

## Installation

> **Requirements:** Python 3.11+ and [uv](https://docs.astral.sh/uv/)

```bash
git clone https://github.com/SHoussam/GitMentor.git
cd GitMentor
uv tool install --editable .
```

This installs `gitr` (and `gitmentor`) globally so you can run it in any repository.

### Optional: Enable automatic error capture for `gitr why`

Add one line to your `~/.zshrc` (or `~/.bashrc`):

```bash
eval "$(gitr init zsh)"   # or: eval "$(gitr init bash)"
```

When a normal `git` command succeeds, nothing extra runs. Only when `git` fails does the hook record the error so `gitr why` knows exactly what broke.

---

## Commands in Action

### 1. `gitr doctor` — Check repository state
Inspects your branch, sync status, conflicts, and working tree. Unlike traditional "health scores", having unsaved edits is shown as normal (`Modified`), not a defect.

```bash
$ gitr doctor
```
```text
+----------------------- Git Mentor - Diagnostic Report ----------------------+
| Repository : GitMentor                                                      |
| Branch     : main                                                           |
| State      : Modified                                                       |
| Findings   : 0 critical · 0 high · 0 warning · 1 info                       |
+-----------------------------------------------------------------------------+

Repository Checks
  OK Repository detected
  OK Tracking branch configured
  OK No merge in progress
  OK No rebase in progress
  OK No conflicts
  i  Working tree has uncommitted changes

  7/8 checks passed (1 informational)
```

---

### 2. `gitr why` — Explain why your last Git command failed
Right after a Git error, run `gitr why` to get a plain-English diagnosis grounded in your live branch and remote status:

```bash
$ git push
! [rejected] feature/auth -> feature/auth (non-fast-forward)

$ gitr why
```
```text
Last Captured Git Failure
  Command   : git push (exit 1)
  Diagnosis : Push rejected (non-fast-forward)
  Why       : origin/feature/auth has commits your local branch is missing.
  Fix       : Rebase or merge remote changes before pushing.
  Next      : git pull --rebase
```

Works completely offline across 18 common Git failures (non-fast-forward pushes, detached `HEAD`, merge conflicts, `index.lock`, divergent branches, SSH `publickey` errors, and more).

---

### 3. `gitr simulate` — Preview blast radius before running risky commands
Shows **exact files and commits** a destructive command will destroy—without touching your repository—and tells you what is `irreversible` vs. `recoverable_via_reflog`:

```bash
$ gitr simulate "git reset --hard HEAD~2"
```
```text
GitMentor — Blast-Radius Simulation
  Command     : git reset --hard HEAD~2
  Risk Level  : CRITICAL (destructive)

Irreversible Losses (2 files)
  x src/auth/session.py   (unstaged modifications discarded)
  x src/auth/tokens.py    (staged changes discarded)

Recoverable via Reflog (2 commits)
  ! 8c41e9a  feat: refresh token rotation
  ! 3a19d02  fix: handle expired oauth state

Safer Alternatives:
  git stash push -u
  git reset --soft HEAD~2
```

**Supported destructive commands:**
- `git reset --hard [target]`
- `git clean -fd` / `-fdx`
- `git push --force` / `--force-with-lease`
- `git branch -D <branch>`
- `git stash drop` / `git stash clear`
- `git checkout -f` / `git restore` / dirty `git switch`

---

### 4. `gitr run` & `gitr undo` — Execute safely with automatic backups
`gitr run` previews the blast radius, asks for confirmation, verifies nothing changed in your repo while you were reading the warning, saves an automatic backup (HEAD + unsaved edits + untracked files), executes the command, and gives you a one-line undo:

```bash
$ gitr run "git clean -fd"
# Shows exact files to be deleted -> asks [y/N] -> saves backup -> runs command
Backup created: refs/gitr/backup/1765140480-clean
Undo with     : gitr undo --apply 1765140480-clean
```

Recover or clean up backups anytime:

```bash
gitr undo --list                  # list backups and their ages
gitr undo --apply <backup-id>     # restore exact commits, edits, and untracked files
gitr undo --prune                 # delete backups older than 7 days (default TTL)
```

---

### 5. Using AI (Optional)
All commands above work **offline with zero API keys**. If you want plain-English explanations or interactive Q&A powered by a local or cloud model, configure a provider once:

```bash
gitr config
```

Or configure directly via flags:

```bash
gitr config --provider ollama --model llama3
gitr config --provider lmstudio --model "meta-llama-3.1-8b-instruct"
gitr config --provider gemini --model gemini-2.5-flash --api-key "YOUR_KEY"
gitr config --provider openai --model gpt-4o --api-key "YOUR_KEY"
```

Supported providers: **Ollama**, **LM Studio** (local/offline), **Gemini**, **OpenAI**, **Anthropic**, and **OpenRouter**.

Once configured, you can use AI in three ways:
- **`gitr explain "<command>"`** — teaches what a command does relative to *your* current branch and repo state (also has a built-in offline fallback if no provider is configured).
- **`gitr ask "<question>"`** — asks your configured model a Git question grounded in only the relevant facts from your repository.
- **`--ai` flag on `why` or `simulate`** — adds plain-English narration on top of the verified deterministic report:

```bash
gitr why --ai
gitr simulate "git push --force" --ai
```

> All core commands also support `--json` (`gitr doctor --json`, `gitr why --json`, `gitr simulate "<cmd>" --json`) for scripts and coding agents.

---

## Architecture & Developer Docs

Internals, Git plumbing details, JSON/MCP contracts, and test architecture live in each module's own `README.md`:

| Folder | What's Documented |
| :--- | :--- |
| [`src/gitmentor/README.md`](src/gitmentor/README.md) | Overall architecture, data flow, and roadmap |
| [`src/gitmentor/safety/README.md`](src/gitmentor/safety/README.md) | Git plumbing commands, TOCTOU fingerprinting, and side-channel backup refs |
| [`src/gitmentor/git/README.md`](src/gitmentor/git/README.md) | Repository analyzer and `RepositorySnapshot` model |
| [`src/gitmentor/diagnostics/README.md`](src/gitmentor/diagnostics/README.md) | Pluggable `CheckRegistry`, severity taxonomy, and 18 error rules |
| [`src/gitmentor/cli/README.md`](src/gitmentor/cli/README.md) | Typer CLI commands, Rich renderers, and zero-overhead shell hooks |
| [`src/gitmentor/ai/README.md`](src/gitmentor/ai/README.md) | Field-projected context builder, handlers, and interactive setup wizard |
| [`src/gitmentor/llm/README.md`](src/gitmentor/llm/README.md) | `BaseProvider` interface, discovery, verification, and adding providers |
| [`src/gitmentor/mcp/README.md`](src/gitmentor/mcp/README.md) | Read-only MCP/JSON wrappers and stable `--json` schemas |
| [`tests/README.md`](tests/README.md) | Test suites and the real-Git golden-repo verification corpus |

---

## License

MIT License — see [LICENSE](LICENSE) for details.

<div align="center">

Made by [Houssam Salek](https://github.com/SHoussam) · Open source and terminal-first

</div>
