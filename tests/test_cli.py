import pytest
from typer.testing import CliRunner
from gitmentor.cli.commands import app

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
