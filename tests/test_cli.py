from unittest.mock import patch, MagicMock
import pytest
from typer.testing import CliRunner
from gitmentor.cli.commands import app
from gitmentor.llm import VerificationResult

runner = CliRunner()


def test_cli_help():
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "Git Mentor AI CLI" in result.stdout


def test_doctor_command_json():
    result = runner.invoke(app, ["doctor", "--json"])
    assert result.exit_code == 0
    assert "repo_path" in result.stdout
    assert "working_tree_clean" in result.stdout


def test_snapshot_command():
    result = runner.invoke(app, ["snapshot"])
    assert result.exit_code == 0
    assert "repository" in result.stdout
    assert "changes" in result.stdout


def test_invalid_repo():
    result = runner.invoke(app, ["doctor", "invalid_non_existent_folder_path"])
    assert result.exit_code == 1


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
