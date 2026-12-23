from unittest.mock import patch, MagicMock
import pytest
from typer.testing import CliRunner
from gitmentor.cli.commands import app
from gitmentor.llm import VerificationResult

runner = CliRunner()


def test_cli_help():
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "Git Mentor AI" in result.stdout
    assert "doctor" in result.stdout
    assert "why" in result.stdout
    assert "explain" in result.stdout
    assert "simulate" in result.stdout
    assert "ask" in result.stdout
    assert "config" in result.stdout


def test_cli_help_hides_low_level_commands():
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    # Low level commands should not be visible in top level help output
    lines = [line.strip() for line in result.stdout.splitlines()]
    command_section = False
    visible_commands = []
    for line in lines:
        if "Commands" in line:
            command_section = True
            continue
        if command_section and line and not line.startswith("-"):
            cmd = line.split()[0]
            visible_commands.append(cmd)

    hidden_cmds = ["snapshot", "objects", "remote", "operations", "reflog", "packfiles", "diffs"]
    for cmd in hidden_cmds:
        assert cmd not in visible_commands, f"Command '{cmd}' should be hidden from --help"


def test_doctor_command_json():
    result = runner.invoke(app, ["doctor", "--json"])
    assert result.exit_code == 0
    assert "repo_path" in result.stdout
    assert "working_tree_clean" in result.stdout
    assert "severity_counts" in result.stdout
    assert "state" in result.stdout
    assert "diagnostics" in result.stdout
    # Scalar health score model must be gone from the JSON contract
    assert "health_score" not in result.stdout
    assert "risk_level" not in result.stdout


def test_doctor_command_human_report():
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0
    assert "Diagnostic Report" in result.stdout or "State" in result.stdout
    assert "Repository Checks" in result.stdout
    assert "Working Tree" in result.stdout


def test_snapshot_command():
    # `snapshot` is defined on the low-level probe app (gitrp), not the public app.
    from gitmentor.cli.low_level_commands import app as low_level_app

    result = runner.invoke(low_level_app, ["snapshot"])
    assert result.exit_code == 0
    assert "repository" in result.stdout
    assert "changes" in result.stdout


def test_invalid_repo():
    result = runner.invoke(app, ["doctor", "invalid_non_existent_folder_path"])
    assert result.exit_code == 1


def test_why_command():
    result = runner.invoke(app, ["why"])
    assert result.exit_code == 0
    assert "Why Report" in result.stdout or "Repository State" in result.stdout


def test_explain_command():
    result = runner.invoke(app, ["explain", "git pull --rebase"])
    assert result.exit_code == 0
    assert "git pull --rebase" in result.stdout
    assert "Command Explanation" in result.stdout


def test_config_command_success():
    mock_res = VerificationResult(
        success=True,
        provider="Gemini",
        model="gemini-2.5-flash",
        message="✓ Connected successfully",
    )
    with patch("gitmentor.cli.commands.verify_provider", return_value=mock_res) as mock_verify, \
         patch("gitmentor.cli.commands.save_config") as mock_save:
        result = runner.invoke(app, [
            "config",
            "--provider", "gemini",
            "--model", "gemini-2.5-flash",
            "--api-key", "valid-key"
        ])
        assert result.exit_code == 0
        assert "Connected successfully" in result.stdout
        assert "Configuration saved successfully" in result.stdout
        mock_save.assert_called_once()


def test_config_command_failure_does_not_save():
    mock_res = VerificationResult(
        success=False,
        provider="Gemini",
        model="gemini-2.5-flash",
        message="✗ Invalid API key.",
        error_type="auth_error",
    )
    with patch("gitmentor.cli.commands.verify_provider", return_value=mock_res) as mock_verify, \
         patch("gitmentor.cli.commands.save_config") as mock_save:
        result = runner.invoke(app, [
            "config",
            "--provider", "gemini",
            "--model", "gemini-2.5-flash",
            "--api-key", "bad-key"
        ])
        assert result.exit_code == 1
        assert "Invalid API key" in result.stdout
        mock_save.assert_not_called()
