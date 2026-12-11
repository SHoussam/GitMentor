# AI Orchestration & Context Projection (`src/gitmentor/ai/`)

Bridges deterministic repository facts with the configured LLM provider. The LLM never guesses repository state—it narrates verified outputs over a minimal, intent-filtered context.

## Modules

| File | Responsibility |
| :--- | :--- |
| `prompt.py` | Deterministic field projection (`INTENT_SNAPSHOT_FIELDS`, `OMITTED_FIELDS`, `project_snapshot()`, `build_projected_context()`) |
| `handlers.py` | Command handlers (`_handle_why`, `_handle_simulate`, `_handle_explain`, `_handle_ask`), `generate_ai_response()`, and Rich Markdown rendering |
| `configurator.py` | Interactive `gitr config` wizard with automatic model discovery and verification-before-saving |
| `local.py` | Local runtime detection for Ollama and LM Studio |

## Context Projection Rules (`prompt.py`)

- `OMITTED_FIELDS = ("packfiles_and_storage", "head_objects")` are stripped defensively for **every** intent so internal storage metadata never bloats prompts.
- Each intent (`why`, `explain`, `simulate`, `ask`) receives only the `RepositorySnapshot` fields relevant to that intent plus the pre-computed deterministic payload (`DiagnosticReport`, `last_failure`, or `SimulationReport`).
- **Offline behavior:** `why` and `simulate` stay offline unless `--ai` is explicitly passed; `explain` uses the configured provider when available and falls back to a deterministic, repo-grounded explanation when unconfigured.
