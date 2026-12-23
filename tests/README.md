# Test Suite (`tests/`)

Run the full suite with:

```bash
uv run pytest
```

## Suites (111 Tests Total)

| File | Coverage |
| :--- | :--- |
| `test_analyzer.py` | GitPython repository inspection and `RepositorySnapshot` creation |
| `test_diagnostics.py` | 4-level severity taxonomy (`critical`/`high`/`warning`/`info`), state classification, and verifying dirty trees are not penalized |
| `test_error_rules.py` | `bash`/`zsh` hook generation, atomic `last_error.json` round-trip, cross-repo filtering, and all 18 canonical error rules |
| `test_safety_golden.py` | **Golden-repo corpus:** 14 real-Git integration tests (using `tmp_path` + local bare remote) proving `predicted_loss >= actual_loss` across all 6 destructive verb families, TOCTOU abort, `gitr run --yes` → `gitr undo --apply`, and `--prune` |
| `test_ai_handlers.py` | Context projection (verifying `packfiles_and_storage` & `head_objects` never leak), mocked `BaseProvider.generate()` calls, offline `explain` fallback, and error handling |
| `test_json_contracts.py` | Schema contracts for `doctor --json`, `why --json`, `simulate --json`, and read-only `gitmentor.mcp.tools` wrappers |
| `test_cli.py` | Typer CLI invocation tests across `commands.app` and `low_level_commands.app` |
| `test_verifier.py` | Provider discovery and live connection verification |

All golden-repo tests run in isolated temporary directories (`tmp_path`) and never modify the host repository.
