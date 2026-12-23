"""Extended CLI coverage (TSK-04): `run`, `undo --apply`, `simulate --json`, `config`.

Every test runs against a real temporary Git repository. Network access and
real AI providers are never used — provider verification is mocked.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from gitmentor.cli.commands import app
from gitmentor.config import settings
from gitmentor.llm import VerificationResult

runner = CliRunner()


# =====================================================================
# Helpers
# =====================================================================
def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=True,
    )


def _init_repo(path: Path) -> Path:
    """Real Git repository with two commits and one dirty tracked file."""
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init", "-b", "main")
    _git(path, "config", "user.email", "test@gitmentor.dev")
    _git(path, "config", "user.name", "GitMentor Test")
    (path / "app.py").write_text("print('v1')\n", encoding="utf-8")
    _git(path, "add", ".")
    _git(path, "commit", "-m", "initial commit")
    (path / "app.py").write_text("print('v2')\n", encoding="utf-8")
    _git(path, "commit", "-am", "second commit")
    # Dirty tracked file that `git reset --hard` would destroy.
    (path / "app.py").write_text("print('precious uncommitted work')\n", encoding="utf-8")
    return path


def _backup_ids(repo: Path) -> list[str]:
    result = runner.invoke(app, ["undo", "--list", "--json", "--path", str(repo)])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    return [b["backup_id"] for b in payload["backups"]]


# =====================================================================
# gitr run
# =====================================================================
def test_run_executes_and_reports_backup_and_recovery(tmp_path):
    repo = _init_repo(tmp_path / "repo")
    dirty = (repo / "app.py").read_text(encoding="utf-8")

    result = runner.invoke(
        app, ["run", "--yes", "git reset --hard HEAD", "--path", str(repo)]
    )

    assert result.exit_code == 0, result.output
    assert "Backup created:" in result.stdout
    assert "Undo with" in result.stdout
    assert "gitr undo --apply " in result.stdout
    # The destructive command really ran.
    assert (repo / "app.py").read_text(encoding="utf-8") == "print('v2')\n"
    # ...and a backup ref exists to recover the discarded work.
    ids = _backup_ids(repo)
    assert len(ids) == 1
    assert dirty == "print('precious uncommitted work')\n"


def test_run_json_payload_contains_backup_and_recovery(tmp_path):
    repo = _init_repo(tmp_path / "repo")

    result = runner.invoke(
        app, ["run", "--yes", "--json", "git reset --hard HEAD", "--path", str(repo)]
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["executed"] is True
    assert payload["aborted_reason"] is None
    assert payload["returncode"] == 0
    assert payload["backup"] is not None
    assert payload["recovery_command"].startswith("gitr undo --apply ")
    assert payload["simulation"]["is_destructive"] is True


def test_run_aborts_on_toctou_mismatch(tmp_path):
    """A stale simulation (repo changed underneath) must abort, not execute."""
    from gitmentor.safety import simulate_command

    repo = _init_repo(tmp_path / "repo")

    # Simulate now, then mutate the repo behind the report's back.
    # The fingerprint hashes `git status --porcelain`, so changing the set of
    # dirty/untracked files invalidates it.
    stale_report = simulate_command(str(repo), "git reset --hard HEAD")
    (repo / "new_file.txt").write_text("appeared after simulation\n", encoding="utf-8")

    with patch("gitmentor.cli.commands.run_simulation", return_value=stale_report):
        result = runner.invoke(
            app, ["run", "--yes", "git reset --hard HEAD", "--path", str(repo)]
        )

    assert result.exit_code == 2, result.output
    assert "toctou_mismatch" in result.stdout
    assert "Aborted" in result.stdout
    # Nothing was destroyed: the dirty file and the new file are untouched.
    assert (repo / "app.py").read_text(encoding="utf-8") == "print('precious uncommitted work')\n"
    assert (repo / "new_file.txt").exists()
    assert _backup_ids(repo) == []


def test_run_user_cancellation_makes_no_changes(tmp_path):
    repo = _init_repo(tmp_path / "repo")

    result = runner.invoke(
        app, ["run", "--path", str(repo), "git reset --hard HEAD"],
        input="n\n",
    )

    assert result.exit_code == 1
    assert "Aborted. No changes were made." in result.stdout
    assert (repo / "app.py").read_text(encoding="utf-8") == "print('precious uncommitted work')\n"
    assert _backup_ids(repo) == []


def test_run_backup_failure_aborts_before_executing(tmp_path, monkeypatch):
    from gitmentor.safety import executor as executor_module

    repo = _init_repo(tmp_path / "repo")
    monkeypatch.setattr(
        executor_module,
        "create_backup",
        lambda *a, **k: (_ for _ in ()).throw(OSError("simulated backup failure")),
    )

    result = runner.invoke(
        app, ["run", "--yes", "git reset --hard HEAD", "--path", str(repo)]
    )

    assert result.exit_code == 3, result.output
    assert "backup_failed" in result.stdout
    assert "NOT executed" in result.stdout
    assert (repo / "app.py").read_text(encoding="utf-8") == "print('precious uncommitted work')\n"


def test_run_invalid_repo_json(tmp_path):
    not_a_repo = tmp_path / "not_a_repo"
    not_a_repo.mkdir()

    result = runner.invoke(app, ["run", "--yes", "--json", "git status", "--path", str(not_a_repo)])

    assert result.exit_code == 1
    payload = json.loads(result.stdout)
    assert "error" in payload


# =====================================================================
# gitr undo --apply
# =====================================================================
def test_undo_apply_restores_discarded_work(tmp_path):
    repo = _init_repo(tmp_path / "repo")
    dirty = "print('precious uncommitted work')\n"

    run_result = runner.invoke(
        app, ["run", "--yes", "git reset --hard HEAD", "--path", str(repo)]
    )
    assert run_result.exit_code == 0, run_result.output
    assert (repo / "app.py").read_text(encoding="utf-8") == "print('v2')\n"

    ids = _backup_ids(repo)
    assert len(ids) == 1

    undo_result = runner.invoke(app, ["undo", "--apply", ids[0], "--path", str(repo)])

    assert undo_result.exit_code == 0, undo_result.output
    assert "Restored backup:" in undo_result.stdout
    assert ids[0] in undo_result.stdout
    # The discarded uncommitted work is back.
    assert (repo / "app.py").read_text(encoding="utf-8") == dirty


def test_undo_apply_json_payload(tmp_path):
    repo = _init_repo(tmp_path / "repo")
    run_result = runner.invoke(
        app, ["run", "--yes", "git reset --hard HEAD", "--path", str(repo)]
    )
    assert run_result.exit_code == 0
    backup_id = _backup_ids(repo)[0]

    result = runner.invoke(
        app, ["undo", "--apply", backup_id, "--json", "--path", str(repo)]
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["restored"]["backup_id"] == backup_id
    assert payload["restored"]["head_oid"]


def test_undo_list_human_output(tmp_path):
    repo = _init_repo(tmp_path / "repo")
    runner.invoke(app, ["run", "--yes", "git reset --hard HEAD", "--path", str(repo)])

    result = runner.invoke(app, ["undo", "--list", "--path", str(repo)])

    assert result.exit_code == 0
    assert "Available GitMentor Backups" in result.stdout
    assert "Restore with: gitr undo --apply <backup-id>" in result.stdout


def test_undo_without_backups(tmp_path):
    repo = _init_repo(tmp_path / "repo")

    result = runner.invoke(app, ["undo", "--path", str(repo)])

    assert result.exit_code == 0
    assert "No GitMentor backups found" in result.stdout


def test_undo_apply_unknown_backup_fails(tmp_path):
    repo = _init_repo(tmp_path / "repo")

    result = runner.invoke(app, ["undo", "--apply", "does-not-exist", "--path", str(repo)])

    assert result.exit_code == 1
    combined = result.stdout + (result.stderr or "")
    assert "Error:" in combined


def test_undo_prune_json(tmp_path):
    repo = _init_repo(tmp_path / "repo")

    result = runner.invoke(app, ["undo", "--prune", "--json", "--path", str(repo)])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload == {"pruned": payload["pruned"], "count": len(payload["pruned"])}


# =====================================================================
# gitr simulate --json
# =====================================================================
def test_simulate_json_contract(tmp_path):
    repo = _init_repo(tmp_path / "repo")

    result = runner.invoke(
        app, ["simulate", "git reset --hard HEAD~1", "--json", "--path", str(repo)]
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)

    # Stable JSON contract used by scripts and coding agents.
    for key in (
        "repo_path",
        "command",
        "verb",
        "is_destructive",
        "risk_level",
        "fingerprint",
        "predicted_losses",
        "lost_files",
        "lost_commits",
        "irreversible_count",
        "reflog_recoverable_count",
        "summary",
        "safer_alternatives",
    ):
        assert key in payload, f"missing JSON key: {key}"

    assert payload["verb"] == "reset"
    assert payload["is_destructive"] is True
    assert payload["risk_level"] == "critical"
    assert "app.py" in payload["lost_files"]
    assert payload["safer_alternatives"]


def test_simulate_json_non_destructive_command(tmp_path):
    repo = _init_repo(tmp_path / "repo")

    result = runner.invoke(app, ["simulate", "git status", "--json", "--path", str(repo)])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["is_destructive"] is False
    assert payload["lost_files"] == []


def test_simulate_json_invalid_repo(tmp_path):
    not_a_repo = tmp_path / "not_a_repo"
    not_a_repo.mkdir()

    result = runner.invoke(
        app, ["simulate", "git status", "--json", "--path", str(not_a_repo)]
    )

    assert result.exit_code == 1
    payload = json.loads(result.stdout)
    assert "error" in payload


def test_simulate_json_malformed_command(tmp_path):
    repo = _init_repo(tmp_path / "repo")

    result = runner.invoke(
        app, ["simulate", '"unbalanced quote', "--json", "--path", str(repo)]
    )

    assert result.exit_code == 1
    payload = json.loads(result.stdout)
    assert "error" in payload


def test_simulate_human_output_mentions_blast_radius(tmp_path):
    repo = _init_repo(tmp_path / "repo")

    result = runner.invoke(
        app, ["simulate", "git reset --hard HEAD~1", "--path", str(repo)]
    )

    assert result.exit_code == 0, result.output
    assert "Blast-Radius" in result.stdout


# =====================================================================
# gitr config
# =====================================================================
def _ok_verification():
    return VerificationResult(
        success=True,
        provider="Gemini",
        model="gemini-2.5-flash",
        message="✓ Connected successfully",
    )


def test_config_requires_model_when_provider_given():
    result = runner.invoke(app, ["config", "--provider", "ollama"])

    assert result.exit_code == 1
    assert "Model must be specified" in result.stdout


def test_config_requires_provider_when_model_given():
    result = runner.invoke(app, ["config", "--model", "llama3"])

    assert result.exit_code == 1
    assert "Provider must be specified" in result.stdout


def test_config_without_flags_runs_interactive_wizard():
    with patch("gitmentor.cli.commands.handle_interactive_config") as mock_wizard:
        result = runner.invoke(app, ["config"])

    assert result.exit_code == 0
    mock_wizard.assert_called_once()


def test_config_flag_help_warns_about_shell_history_leak():
    result = runner.invoke(app, ["config", "--help"])

    assert result.exit_code == 0
    assert "shell history" in result.stdout
    assert "GITMENTOR_API_KEY" in result.stdout


def test_config_saves_verified_credentials_to_tight_file(tmp_path, monkeypatch):
    """End-to-end config save: mocked verification, real 0600 file write."""
    config_file = tmp_path / ".gitmentor.json"
    monkeypatch.setattr(settings, "CONFIG_FILE_PATH", config_file)
    monkeypatch.delenv(settings.API_KEY_ENV_VAR, raising=False)

    with patch(
        "gitmentor.cli.commands.verify_provider", return_value=_ok_verification()
    ):
        result = runner.invoke(
            app,
            [
                "config",
                "--provider", "gemini",
                "--model", "gemini-2.5-flash",
                "--api-key", "secret-key-123",
                "--base-url", "https://generativelanguage.googleapis.com",
            ],
        )

    assert result.exit_code == 0, result.output
    assert "Connected successfully" in result.stdout
    assert "Configuration saved successfully" in result.stdout

    saved = json.loads(config_file.read_text(encoding="utf-8"))
    assert saved["ai_provider"] == "gemini"
    assert saved["ai_model"] == "gemini-2.5-flash"
    assert saved["api_key"] == "secret-key-123"
    assert saved["ai_base_url"] == "https://generativelanguage.googleapis.com"
    assert (config_file.stat().st_mode & 0o777) == 0o600


def test_config_verification_failure_does_not_write_file(tmp_path, monkeypatch):
    config_file = tmp_path / ".gitmentor.json"
    monkeypatch.setattr(settings, "CONFIG_FILE_PATH", config_file)

    failure = VerificationResult(
        success=False,
        provider="Gemini",
        model="gemini-2.5-flash",
        message="✗ Invalid API key.",
        error_type="auth_error",
    )
    with patch("gitmentor.cli.commands.verify_provider", return_value=failure):
        result = runner.invoke(
            app,
            ["config", "--provider", "gemini", "--model", "g", "--api-key", "bad"],
        )

    assert result.exit_code == 1
    assert "Invalid API key" in result.stdout
    assert not config_file.exists()


def test_config_preserves_existing_values_for_omitted_flags(tmp_path, monkeypatch):
    config_file = tmp_path / ".gitmentor.json"
    config_file.write_text(
        json.dumps(
            {
                "ai_provider": "ollama",
                "ai_model": "llama3",
                "api_key": "",
                "ai_base_url": "http://localhost:11434",
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(settings, "CONFIG_FILE_PATH", config_file)

    with patch("gitmentor.cli.commands.verify_provider", return_value=_ok_verification()):
        result = runner.invoke(
            app, ["config", "--provider", "ollama", "--model", "llama3:latest"]
        )

    assert result.exit_code == 0, result.output
    saved = json.loads(config_file.read_text(encoding="utf-8"))
    assert saved["ai_model"] == "llama3:latest"
    assert saved["ai_base_url"] == "http://localhost:11434"


def test_config_env_api_key_is_used_for_verification(tmp_path, monkeypatch):
    """GITMENTOR_API_KEY must be picked up instead of the stored key."""
    config_file = tmp_path / ".gitmentor.json"
    config_file.write_text(
        json.dumps(
            {"ai_provider": "gemini", "ai_model": "gemini-2.5-flash", "api_key": "stored"}
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(settings, "CONFIG_FILE_PATH", config_file)
    monkeypatch.setenv(settings.API_KEY_ENV_VAR, "env-override-key")

    with patch(
        "gitmentor.cli.commands.verify_provider", return_value=_ok_verification()
    ) as mock_verify:
        result = runner.invoke(app, ["config", "--provider", "gemini", "--model", "m"])

    assert result.exit_code == 0, result.output
    assert mock_verify.call_args.kwargs["api_key"] == "env-override-key"
