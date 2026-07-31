<div align="center">

# 🧠 Git Mentor

**A terminal-first, open-source Git intelligence platform**

[![Python](https://img.shields.io/badge/Python-3.14+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![License](https://img.shields.io/badge/License-MIT-green?style=for-the-badge)](LICENSE)
[![Status](https://img.shields.io/badge/Phase-1%20Complete-brightgreen?style=for-the-badge)]()
[![Tests](https://img.shields.io/badge/Tests-8%20Passing-success?style=for-the-badge)]()

*A small but very intelligent Git expert living inside your terminal.*

</div>

---

## What Is Git Mentor AI?

**Git Mentor AI** (`gm`) is not another generic AI wrapper. It is a Git intelligence engine that reads your live repository state, retrieves relevant documentation, and uses a pluggable LLM backend to explain problems, simulate risky commands, and teach you Git — all without ever leaving your terminal.

```
User / command / error
        |
        v
Repository Analyzer          ← reads your repo live
        |
        v
Context Selector + RAG       ← retrieves only relevant Git docs
        |
        v
LLM Provider (local or cloud) ← Ollama, Gemini, OpenAI, Anthropic, OpenRouter
        |
        v
Explanation / Simulation / Safer Action
```

The LLM is replaceable. The repository analysis, context selection, and safety logic are the core.

---

## Features

| Feature | Status |
| :--- | :--- |
| `gm doctor` — Rich terminal repository health report | ✅ Phase 1 |
| `gm snapshot` — Full structured JSON repository snapshot | ✅ Phase 1 |
| Granular inspection commands (`objects`, `reflog`, `diffs`, `remote`, etc.) | ✅ Phase 1 |
| LLM provider abstraction (Ollama, Gemini, OpenAI, Anthropic, OpenRouter) | 🔜 Phase 2 |
| RAG pipeline (Pro Git book, Git docs, team playbooks) | 🔜 Phase 3 |
| `gm explain <command>` — Step-by-step command explanations | 🔜 Phase 4 |
| `gm why` — Context-aware error diagnosis | 🔜 Phase 4 |
| `gm simulate <command>` — Risk preview before execution | 🔜 Phase 5 |
| Safety layer — Warns before destructive commands | 🔜 Phase 5 |
| `gm ask` — Interactive terminal REPL | 🔜 Phase 6 |
| `gm learn <topic>` — Guided Git lessons | 🔜 Phase 6 |

---

## Installation

> **Requirements:** Python 3.14+ and [uv](https://docs.astral.sh/uv/)

### Clone the repository

```bash
git clone https://github.com/SHoussam/GitMentor.git
cd GitMentor
```

### Install as a global tool

This makes `gm` and `gitmentor` available **in every directory** on your system:

```bash
uv tool install --editable .
```

You should see:

```
Installed 2 executables: gitmentor, gm
```

### Install in project-local mode only

If you only want the commands available inside this project's environment:

```bash
uv pip install -e .
# Then use:
uv run gm doctor
```

---

## ⚠️ PowerShell Users — Read This

PowerShell has a built-in alias `gm` that maps to `Get-Member`. This will intercept your command before it reaches Git Mentor AI.

**Use `gitmentor` instead — it is identical and has no conflicts:**

```powershell
gitmentor doctor
gitmentor snapshot
gitmentor explain "git rebase origin/main"
```

**Or permanently remove the PowerShell alias** by adding this line to your PowerShell profile (`$PROFILE`):

```powershell
Remove-Item Alias:gm -ErrorAction SilentlyContinue
```

Then restart your terminal and `gm` will work normally.

**On bash, zsh, cmd.exe, or Git Bash — `gm` works with no issues.**

---

## Usage

### `gm doctor`

Inspect your repository health and Git state with a beautiful terminal report.

```bash
gm doctor
```

Example output:

```
┌──────────────── 🩺 Git Mentor AI - Doctor Report ────────────────┐
│ Repository: /path/to/your/project                                │
│ Active Branch: main                                              │
│ Status: 🟡 Modified                                              │
└──────────────────────────────────────────────────────────────────┘
┌─────────────────────────────── Files & Diffs ───────────────────────────────┐
│ 📁 Working Tree Overview                                                    │
│ ├── Staged Files (2)                                                        │
│ │   ├── + src/feature.py                                                    │
│ │   └── + src/utils.py                                                      │
│ ├── Unstaged Changes (1)                                                    │
│ │   └── M README.md                                                         │
│ └── Untracked Files (3)                                                     │
└─────────────────────────────────────────────────────────────────────────────┘
┌──────────────────────────── Remote & Operations ────────────────────────────┐
│ ⚙️  Operations & Remote Tracking                                             │
│ ├── ✓ No active state operations or conflicts                               │
│ └── Tracking: origin/main                                                   │
│     ├── Ahead: 2 commit(s)                                                  │
│     └── Behind: 0 commit(s)                                                 │
└─────────────────────────────────────────────────────────────────────────────┘
💡 Doctor Recommendations
• You have 2 local commit(s) ready to push.
```

Output JSON instead:

```bash
gm doctor --json
```

### `gm snapshot`

Generate the full structured `RepositorySnapshot` as JSON — useful for piping into other tools or debugging.

```bash
gm snapshot
```

### Granular Inspection Commands

```bash
gm objects      # HEAD commit, tree, and blob objects
gm reflog       # Recent reflog entries for recovery
gm packfiles    # Low-level disk footprint (packfiles, loose objects)
gm operations   # Active merge / rebase / cherry-pick / conflicts
gm diffs        # Staged, unstaged, and untracked file changes
gm remote       # Ahead/behind commit counts vs. remote tracking branch
```

Pass a custom path to inspect any repository:

```bash
gm doctor /path/to/other/repo
gm snapshot /path/to/other/repo --reflog-count 10
```

---

## Repository Snapshot Format

Every command ultimately reads from a single, structured `RepositorySnapshot`:

```json
{
  "repo_path": "/path/to/project",
  "branch": "feature/login",
  "working_tree_clean": false,
  "remote_relationship": {
    "ahead": 2,
    "behind": 0,
    "tracking_branch": "origin/feature/login"
  },
  "operations_state": {
    "merge_in_progress": false,
    "rebase_in_progress": false,
    "cherry_pick_in_progress": false,
    "conflicts": []
  },
  "diffs": {
    "unstaged_modified_files": ["README.md"],
    "staged_files": ["src/feature.py"],
    "untracked_files": ["notes.txt"]
  },
  "head_objects": { "commit": { ... }, "tree": { ... }, "sample_blobs": [...] },
  "packfiles_and_storage": { "packfile_count": 1, "loose_objects": "4", ... },
  "reflog": ["abc1234 HEAD@{0}: commit: feat: add login", "..."]
}
```

---

## Project Architecture

```
src/gitmentor/
├── main.py                    # CLI entry point
├── git/
│   ├── analyzer.py            # Low-level Git diagnostics (GitPython)
│   └── snapshot.py            # RepositorySnapshot dataclass & factory
├── cli/
│   ├── commands.py            # Typer command definitions
│   └── formatter.py           # Rich terminal report renderer
└── config/
    └── settings.py            # Configuration structure

tests/
├── test_analyzer.py           # Analyzer & snapshot unit tests
└── test_cli.py                # CLI invocation tests
```

---

## Development

### Run tests

```bash
uv run pytest
```

### Run a command in development

```bash
uv run gm doctor
uv run gm snapshot --json
```

---

## Build Phases

| Phase | Focus | Status |
| :--- | :--- | :--- |
| **Phase 1** | Repository analyzer, `gm doctor`, snapshot engine | ✅ Complete |
| **Phase 2** | LLM provider abstraction (local + cloud) | 🔜 Planned |
| **Phase 3** | RAG knowledge base (Git docs, Pro Git) | 🔜 Planned |
| **Phase 4** | `gm explain`, `gm why` — command explanations & error diagnosis | 🔜 Planned |
| **Phase 5** | `gm simulate`, safety layer — risk previews & confirmations | 🔜 Planned |
| **Phase 6** | `gm ask`, `gm learn` — interactive REPL and guided lessons | 🔜 Planned |

> **Phase 1 is intentionally built without AI.** If the repository analyzer does not work reliably on its own, the rest of the system would be unstable. Once the snapshot is solid, adding the model becomes straightforward.

---

## Supported LLM Providers *(Phase 2)*

| Provider | Type |
| :--- | :--- |
| [Ollama](https://ollama.com/) | Local (offline, private) |
| [OpenAI](https://openai.com/) | Cloud |
| [Anthropic](https://anthropic.com/) | Cloud |
| [Gemini](https://ai.google.dev/) | Cloud |
| [OpenRouter](https://openrouter.ai/) | Cloud (multi-model gateway) |

---

## Safety Philosophy *(Phase 5)*

Git Mentor AI will never blindly execute destructive commands. The safety layer will:

- Detect risky commands like `git reset --hard`, `git push --force`, `git clean -fd`, `git branch -D`
- Explain the consequences in plain language before any action is taken
- Suggest safer alternatives (e.g. `--force-with-lease` instead of `--force`)
- Require confirmation — or a second confirmation for high-risk operations

---

## Contributing

This project is built to be modular. Contributors can extend individual components without touching the whole system.

Areas open for contribution:
- **Analyzers** — Additional Git state inspection and metrics
- **LLM Providers** — Add new model backends (Phase 2+)
- **Safety Policies** — New risky command patterns and mitigation strategies
- **Documentation** — Usage examples, guides, and tutorials
- **Plugins** — Docker, Kubernetes, CI/CD, GitHub Actions integrations *(long-term)*

Please open an issue or draft PR to discuss your changes before starting.

---

## License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.

---

<div align="center">

Made by [Houssam Salek](https://github.com/SHoussam) · Open source and terminal-first

</div>
