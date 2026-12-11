# GitMentor Architecture (`src/gitmentor/`)

GitMentor is structured around a **deterministic-first** pipeline: Git state inspection, error diagnosis, blast-radius simulation, and backup/undo all execute locally without any LLM. The LLM layer is strictly an optional narrator over already-verified facts.

## Data Flow

```text
Failed git command / destructive command
        │
        ▼
git/          ── GitPython analyzer & RepositorySnapshot
        │
        ▼
diagnostics/  ── CheckRegistry (severity findings) + 18 canonical error rules
safety/       ── Git plumbing blast-radius simulator + TOCTOU + expiring backups
        │
        ▼
cli/ & mcp/   ── Rich terminal rendering OR stable read-only --json / MCP wrappers
        │
        ▼  (optional: --ai, `explain`, `ask`)
ai/ & llm/    ── Field-projected context builder -> pluggable BaseProvider.generate()
```

## Package Map

| Package | Responsibility | Details |
| :--- | :--- | :--- |
| `git/` | Low-level repo inspection and `RepositorySnapshot` factory | [git/README.md](git/README.md) |
| `diagnostics/` | Pluggable checks, severity taxonomy, and failed-command error rules | [diagnostics/README.md](diagnostics/README.md) |
| `safety/` | Deterministic command parser, blast-radius simulator, TOCTOU executor, and expiring backups | [safety/README.md](safety/README.md) |
| `cli/` | Public Typer CLI (`gitr`), developer CLI (`gitrp`), Rich formatters, and shell hooks | [cli/README.md](cli/README.md) |
| `ai/` | Field-projected prompt builder, command handlers, local model detection, setup wizard | [ai/README.md](ai/README.md) |
| `llm/` | `BaseProvider` interface, provider registry, model discovery, live verifier, 6 providers | [llm/README.md](llm/README.md) |
| `mcp/` | Read-only JSON/MCP adapter (`gitr_doctor`, `gitr_why`, `gitr_simulate`) | [mcp/README.md](mcp/README.md) |
| `config/` | Local configuration persistence (`settings.py`) | — |

## Roadmap Status

- **Completed:** Repo analyzer & snapshot, severity-based diagnostics, opt-in shell hook + 18-rule `why`, deterministic 6-verb `simulate`, TOCTOU-guarded `run` + expiring `undo`, 14-test golden-repo corpus, live `BaseProvider.generate()` with field projection, read-only MCP/JSON adapter.
- **Next:** Real-user friction/comprehension testing, runnable MCP `stdio` server entrypoint over `mcp/tools.py`, PyPI / `uv tool install gitmentor` packaging.
- **Deferred:** Pro Git RAG knowledge base, `gitr learn` interactive lessons.
