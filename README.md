<div align="center">

# 🧠 Git Mentor

**A terminal-first, open-source Git intelligence platform**

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![License](https://img.shields.io/badge/License-MIT-green?style=for-the-badge)](LICENSE)
[![Phase](https://img.shields.io/badge/Phase-2%20Complete-brightgreen?style=for-the-badge)]()
[![Tests](https://img.shields.io/badge/Tests-22%20Passing-success?style=for-the-badge)]()

*A small but very intelligent Git expert living inside your terminal.*

</div>

---

## What Is Git Mentor AI?

**Git Mentor AI** (`gitr`) is not another generic AI wrapper. It is a Git intelligence engine that reads your live repository state, retrieves relevant documentation, and uses a pluggable LLM backend to explain problems, simulate risky commands, and teach you Git — all without ever leaving your terminal.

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
LLM Provider (local or cloud) ← Ollama, LM Studio, Gemini, OpenAI, Anthropic, OpenRouter
        |
        v
Explanation / Simulation / Safer Action
```

The LLM is replaceable. The repository analysis, context selection, and safety logic are the core.

---

## Features

| Feature | Status |
| :--- | :--- |
| `gitr doctor` — Rich terminal repository health report | ✅ Phase 1 |
| `gitr snapshot` — Full structured JSON repository snapshot | ✅ Phase 1 |
| Granular inspection commands (`objects`, `reflog`, `diffs`, `remote`, etc.) | ✅ Phase 1 |
| LLM provider abstraction (Ollama, LM Studio, Gemini, OpenAI, Anthropic, OpenRouter) | ✅ Phase 2 |
| `gitr config` — Interactive provider setup with automatic model discovery | ✅ Phase 2 |
| Verified configuration — connection tested before saving | ✅ Phase 2 |
| Recovery menu on failure (retry, change key/model/provider) | ✅ Phase 2 |
| `gitr run` / `gitr ask` — AI prompt payload generation | ✅ Phase 2 |
| RAG pipeline (Pro Git book, Git docs, team playbooks) | 🔜 Phase 3 |
| `gitr explain <command>` — Step-by-step command explanations | 🔜 Phase 4 |
| `gitr why` — Context-aware error diagnosis | 🔜 Phase 4 |
| `gitr simulate <command>` — Risk preview before execution | 🔜 Phase 5 |
| Safety layer — Warns before destructive commands | 🔜 Phase 5 |
| `gitr learn <topic>` — Guided Git lessons | 🔜 Phase 6 |

---

## Installation

> **Requirements:** Python 3.11+ and [uv](https://docs.astral.sh/uv/)

### Clone the repository

```bash
git clone https://github.com/SHoussam/GitMentor.git
cd GitMentor
```

### Install as a global tool

This makes `gitr` and `gitmentor` available **in every directory** on your system:

```bash
uv tool install --editable .
```

You should see:

```
Installed 2 executables: gitmentor, gitr
```

### Install in project-local mode only

If you only want the commands available inside this project's environment:

```bash
uv pip install -e .
# Then use:
uv run gitr doctor
```

---

## Usage

### `gitr doctor`

Inspect your repository health and Git state with a beautiful terminal report.

```bash
gitr doctor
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
gitr doctor --json
```

### `gitr snapshot`

Generate the full structured `RepositorySnapshot` as JSON — useful for piping into other tools or debugging.

```bash
gitr snapshot
```

### Granular Inspection Commands

```bash
gitr objects      # HEAD commit, tree, and blob objects
gitr reflog       # Recent reflog entries for recovery
gitr packfiles    # Low-level disk footprint (packfiles, loose objects)
gitr operations   # Active merge / rebase / cherry-pick / conflicts
gitr diffs        # Staged, unstaged, and untracked file changes
gitr remote       # Ahead/behind commit counts vs. remote tracking branch
```

Pass a custom path to inspect any repository:

```bash
gitr doctor /path/to/other/repo
gitr snapshot /path/to/other/repo --reflog-count 10
```

---

### `gitr config` — AI Provider Setup

Configure your preferred AI provider interactively:

```bash
gitr config
```

The wizard will:

1. **Ask you to select a provider** (cloud or local).
2. **Fetch available models automatically** from the provider API.
3. **Present a selection menu** with the recommended model pre-highlighted.
4. **Prompt for your API key** (hidden while typing, skipped for local providers).
5. **Verify the connection** with a real test request before saving anything.

Example flow:

```
--- GitMentor AI Setup Wizard ---
? Select AI Provider: Cloud: Gemini (gemini)

⏳ Fetching available models...
? Select Model
❯ gemini-2.5-flash (Recommended)
  gemini-2.5-pro
  gemini-2.0-flash
  ...

? Enter your Gemini API Key: **********************

⏳ Verifying connection...

✓ Connected successfully
✓ Provider: Gemini
✓ Model: gemini-2.5-flash

Saving configuration...
✓ Configuration saved successfully.
```

#### Configure via flags (also verifies before saving)

```bash
gitr config --provider gemini --model gemini-2.5-flash --api-key "YOUR_KEY"
gitr config --provider openai --model gpt-4o --api-key "YOUR_KEY"
gitr config --provider ollama --model llama3
gitr config --provider lmstudio --model "meta-llama-3.1-8b-instruct"
```

#### Recovery on failure

If verification fails, you are **not** kicked out. Instead:

```
✗ Invalid API key.

? Select Option:
❯ Retry verification
  Change API key
  Change model
  Change provider
  Cancel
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
  "head_objects": { "commit": { "..." }, "tree": { "..." }, "sample_blobs": ["..."] },
  "packfiles_and_storage": { "packfile_count": 1, "loose_objects": "4" },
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
│   ├── gitr.py                # Full repository schema builder
│   └── snapshot.py            # RepositorySnapshot dataclass & factory
├── cli/
│   ├── commands.py            # Typer command definitions
│   └── formatter.py           # Rich terminal report renderer
├── ai/
│   ├── configurator.py        # Interactive setup wizard & recovery loop
│   ├── handlers.py            # AI config guard & payload handler
│   ├── local.py               # Local provider detection (Ollama, LM Studio)
│   └── prompt.py              # AI prompt builder
├── llm/
│   ├── base.py                # BaseProvider interface, ModelInfo, VerificationResult
│   ├── registry.py            # Provider registry (register / get / list)
│   ├── verifier.py            # verify_provider() — live connection check
│   ├── discovery.py           # list_models() — model discovery layer
│   └── providers/
│       ├── gemini.py          # Gemini (google-genai)
│       ├── openai.py          # OpenAI
│       ├── anthropic.py       # Anthropic
│       ├── ollama.py          # Ollama (httpx)
│       ├── lmstudio.py        # LM Studio (OpenAI-compatible)
│       └── openrouter.py      # OpenRouter (httpx + openai)
└── config/
    └── settings.py            # load_config / save_config

tests/
├── test_analyzer.py           # Analyzer & snapshot unit tests
├── test_cli.py                # CLI invocation & config verification tests
└── test_verifier.py           # Provider verification & discovery tests
```

---

## Development

### Run tests

```bash
uv run pytest
```

### Run a command in development

```bash
uv run gitr doctor
uv run gitr snapshot --json
uv run gitr config
```

---

## Build Phases

| Phase | Focus | Status |
| :--- | :--- | :--- |
| **Phase 1** | Repository analyzer, `gitr doctor`, snapshot engine | ✅ Complete |
| **Phase 2** | LLM provider abstraction, verified interactive configuration, AI payload generation | ✅ Complete |
| **Phase 3** | RAG knowledge base (Git docs, Pro Git) | 🔜 Planned |
| **Phase 4** | `gitr explain`, `gitr why` — command explanations & error diagnosis | 🔜 Planned |
| **Phase 5** | `gitr simulate`, safety layer — risk previews & confirmations | 🔜 Planned |
| **Phase 6** | `gitr learn` — interactive REPL and guided lessons | 🔜 Planned |

> **Phase 2 is now complete!** Run `gitr config` to set up your AI provider with automatic model discovery and live connection verification. The configuration is only saved after a successful test call — invalid credentials are never written to disk.

---

## Supported AI Providers

| Provider | Type | Models discovered automatically |
| :--- | :--- | :--- |
| [Gemini](https://ai.google.dev/) | ☁️ Cloud | ✅ Yes |
| [OpenAI](https://openai.com/) | ☁️ Cloud | ✅ Yes |
| [Anthropic](https://anthropic.com/) | ☁️ Cloud | ✅ Yes |
| [OpenRouter](https://openrouter.ai/) | ☁️ Cloud (multi-model) | ✅ Yes |
| [Ollama](https://ollama.com/) | 🖥️ Local (offline, private) | ✅ Yes (from running instance) |
| [LM Studio](https://lmstudio.ai/) | 🖥️ Local (offline, private) | ✅ Yes (from running instance) |

### Adding a new provider

Create a class in `src/gitmentor/llm/providers/` that extends `BaseProvider`:

```python
from gitmentor.llm.base import BaseProvider, ModelInfo, VerificationResult

class MyProvider(BaseProvider):
    id = "myprovider"
    display_name = "My Provider"
    is_cloud = True

    def list_models(self, api_key=None, base_url=""):
        ...

    def verify(self, model, api_key="", base_url=""):
        ...

    def generate(self, prompt, model, api_key="", base_url=""):
        ...
```

Then register it in `src/gitmentor/llm/providers/__init__.py`:

```python
from gitmentor.llm.providers.myprovider import MyProvider
register_provider(MyProvider())
```

That's all — the CLI, wizard, and verification system pick it up automatically.

---

> **Note on LM Studio authentication:** If you get a *401 Unauthorized* error when running `gitr config` with LM Studio, disable API authentication in LM Studio: open the **Local Server** (`<->`) tab → uncheck **"Require API Key"** in the server settings panel. Then re-run `gitr config`.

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
- **LLM Providers** — Add new model backends (see "Adding a new provider" above)
- **Safety Policies** — New risky command patterns and mitigation strategies
- **Documentation** — Usage examples, guides, and tutorials
- **Plugins** — Docker, Kubernetes, CI/CD, GitHub Actions integrations *(long-term)*

Please open an issue or draft PR to discuss your changes before starting.

---

## License

This project is licensed under the **MIT License** — see the [LICENSE](Git_Mentor.docx) file for details.

---

<div align="center">

Made by [Houssam Salek](https://github.com/SHoussam) · Open source and terminal-first

</div>
