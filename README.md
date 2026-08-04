<div align="center">

#  Git Mentor

**A terminal-first, open-source Git intelligence platform**

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![License](https://img.shields.io/badge/License-MIT-green?style=for-the-badge)](LICENSE)
[![Phase](https://img.shields.io/badge/Phase-3%20Active-brightgreen?style=for-the-badge)]()
[![Tests](https://img.shields.io/badge/Tests-31%20Passing-success?style=for-the-badge)]()

*A small but very intelligent Git expert living inside your terminal.*

</div>

---

## What Is Git Mentor AI?

**Git Mentor AI** (`gitr`) is not another generic AI wrapper. It is a Git intelligence engine that reads your live repository state, executes pluggable diagnostic checks, evaluates repository health, and uses a modular LLM backend to explain problems (`why`), teach concepts (`explain`), simulate risky commands (`simulate`), and assist you — all without leaving your terminal.

```
User Intent / Command
        │
        ▼
Repository Analyzer (GitPython)
        │
        ▼
Snapshot Builder
        │
        ▼
Diagnostics Engine (Health Score & Pluggable Checks)
        │
        ▼
Doctor Renderer / AI Advisory Engine (Ollama, LM Studio, Gemini, OpenAI, Anthropic, OpenRouter)
        │
        ▼
Diagnostic Report / Contextual Guidance / Command Simulation
```

The LLM is replaceable. The repository analysis, diagnostic checks, health scoring, and context selection form the core engine.

---

## Features & Commands

| Command | Purpose | Status |
| :--- | :--- | :--- |
| `gitr doctor` (or `gitr dok`) | Diagnostic checks, Health Score (0-100), Risk Level, and recommendations | ✅ Active |
| `gitr why` | Explains active repository issues, risks, and ongoing state operations | ✅ Active |
| `gitr explain <command>` | Teaches Git concepts and explains command behavior relative to repo state | ✅ Active |
| `gitr simulate <command>` | Simulates and analyzes an intended Git command before execution | ✅ Active |
| `gitr ask <query>` | Asks Git Mentor AI for advice or command guidance | ✅ Active |
| `gitr config` | Interactive AI provider configuration with live connection verification | ✅ Active |
| Diagnostic Engine | Pluggable `CheckRegistry` for modular health checks without core changes | ✅ Active |

> **Note:** Low-level implementation commands (`snapshot`, `objects`, `remote`, `operations`, `reflog`, `packfiles`, `diffs`) remain available internally for developer mode, but are hidden from standard `--help` to present a clean, high-level user interface.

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

### `gitr doctor` — Diagnostic Health Report

Inspect your repository health, run independent diagnostic checks, and get a dynamic Health Score and Risk Level.

```bash
gitr doctor
```

Example output:

```
+------------------------ Git Mentor - Health Report -------------------------+
| Repository  : GitMentor                                                     |
| Branch      : main                                                          |
| Health Score: 95/100                                                        |
| Risk Level  : Low                                                           |
+-----------------------------------------------------------------------------+

Repository Checks
  OK Repository detected
  OK Git version supported
  ! Working tree clean
  OK Tracking branch configured
  OK No merge in progress
  OK No rebase in progress
  OK No conflicts
  OK Repository synchronized

  7/8 checks passed (1 warning)

Working Tree
  Unstaged modified files (2):
    M src/gitmentor/cli/commands.py
    M tests/test_cli.py

Repository State & Remote Status
  No active state operations or conflicts
  Tracking Branch : origin/main
  Sync Status     : Up to date

Recommendations
  Action: Review changes with 'git diff' or commit your work.

Next Commands
  Run: gitr simulate git status

Analysis completed in 0 ms
```

Output as structured JSON with diagnostics payload:

```bash
gitr doctor --json
```

---

### `gitr why` — State & Error Diagnosis

Analyze active repository issues, unmerged conflicts, active merges/rebases, or detached HEAD states to get immediate explanations and fixes:

```bash
gitr why
```

---

### `gitr explain` — Concept & Command Teaching

Learn what a Git command does and how it will impact your specific repository state before running it:

```bash
gitr explain "git pull --rebase"
```

---

### `gitr simulate` — Risk Preview

Simulate an intended command against live repository diagnostics to catch potential conflicts or data loss early:

```bash
gitr simulate "git push --force"
```

---

### `gitr config` — AI Provider Setup

Configure your preferred AI provider interactively:

```bash
gitr config
```

Configure directly via flags:

```bash
gitr config --provider gemini --model gemini-2.5-flash --api-key "YOUR_KEY"
gitr config --provider openai --model gpt-4o --api-key "YOUR_KEY"
gitr config --provider ollama --model llama3
gitr config --provider lmstudio --model "meta-llama-3.1-8b-instruct"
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
├── diagnostics/               # Pluggable Repository Diagnostic Engine
│   ├── checks.py              # BaseDiagnosticCheck & CheckRegistry
│   └── engine.py              # Health score calculation & diagnostic report
├── cli/
│   ├── commands.py            # Public & hidden Typer command definitions
│   └── formatter.py           # Clean Rich terminal report renderer
├── ai/
│   ├── configurator.py        # Interactive setup wizard & recovery loop
│   ├── handlers.py            # AI advisory & command intention handlers
│   ├── local.py               # Local provider detection (Ollama, LM Studio)
│   └── prompt.py              # AI prompt & diagnostic payload builder
├── llm/
│   ├── base.py                # BaseProvider interface, ModelInfo, VerificationResult
│   ├── registry.py            # Provider registry
│   ├── verifier.py            # Live connection verifier
│   └── providers/             # Gemini, OpenAI, Anthropic, Ollama, LM Studio, OpenRouter
└── config/
    └── settings.py            # Config storage

tests/
├── test_analyzer.py           # Analyzer & snapshot unit tests
├── test_diagnostics.py        # Pluggable checks & health score tests
├── test_cli.py                # CLI invocation & command interface tests
└── test_verifier.py           # Provider verification & discovery tests
```

---

## Development

### Run tests

```bash
uv run pytest
```

### Run CLI commands in development

```bashuv run gitr doctor
 dok       Inspect repository health and Git state with diagnostic checks and health score.                                                                                                                                       │
│ doctor    Inspect repository health and Git state with diagnostic checks and health score.                                                                                                                                       │
│ why       Explain active repository issues, risks, and why state operations are occurring.                                                                                                                                       │
│ explain   Teaches underlying Git concepts and explains command behavior relative to your repository state.                                                                                                                       │
│ run       Simulate and analyze an intended Git command before executing it.                                                                                                                                                      │
│ simulate  Simulate and analyze an intended Git command before executing it.                                                                                                                                                      │
│ ask       Ask Git Mentor AI for advice or guidance on Git operations.                                                                                                                                                            │
│ config    Configure AI provider, model, and API keys for GitMentor interactively or via flags. 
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

---

## License

This project is licensed under the **MIT License** — see the [LICENSE](Git_Mentor.docx) file for details.

---

<div align="center">

Made by [Houssam Salek](https://github.com/SHoussam) · Open source and terminal-first

</div>
