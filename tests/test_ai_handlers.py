"""Tests for TSK-07: intent-based context projection and live `BaseProvider.generate()` wiring.

Covers:
- deterministic field projection (no `packfiles_and_storage` / `head_objects` in prompts),
- live `generate()` invocation for `ask` / `explain` / `why --ai` / `simulate --ai`,
- graceful handling of missing config, unknown providers, and provider exceptions.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import List, Optional
from unittest.mock import Mock

import pytest
from typer.testing import CliRunner

from gitmentor.ai import handlers
from gitmentor.ai.prompt import (
    INTENT_SNAPSHOT_FIELDS,
    OMITTED_FIELDS,
    build_projected_context,
    project_snapshot,
)
from gitmentor.cli.commands import app
from gitmentor.config import settings
from gitmentor.git.snapshot import get_repository_snapshot
from gitmentor.llm import registry
from gitmentor.llm.base import BaseProvider, ModelInfo, VerificationResult

runner = CliRunner()

NARRATION = "Use `git revert` to undo a published commit safely."


class FakeProvider(BaseProvider):
    """Minimal in-memory provider that records every generate() call."""

    id = "fake"
    display_name = "Fake Provider"
    is_cloud = False

    def __init__(self, response: str = NARRATION, error: Optional[Exception] = None):
        self.response = response
        self.error = error
        self.calls: List[dict] = []

    def list_models(self, api_key: Optional[str] = None, base_url: str = "") -> List[ModelInfo]:
        return [ModelInfo(id="fake-model", display_name="Fake Model", recommended=True)]

    def verify(self, model: str, api_key: str = "", base_url: str = "") -> VerificationResult:
        return VerificationResult(True, self.id, model, "ok")

    def generate(self, prompt: str, model: str, api_key: str = "", base_url: str = "") -> str:
        self.calls.append(
            {"prompt": prompt, "model": model, "api_key": api_key, "base_url": base_url}
        )
        if self.error is not None:
            raise self.error
        return self.response


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "repo"
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-b", "main"], cwd=str(path), check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "t@gitmentor.dev"], cwd=str(path), check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=str(path), check=True, capture_output=True)
    (path / "file.txt").write_text("hello\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=str(path), check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=str(path), check=True, capture_output=True)
    return path


@pytest.fixture()
def fake_provider(monkeypatch) -> FakeProvider:
    provider = FakeProvider()
    monkeypatch.setitem(registry._PROVIDERS, "fake", provider)
    return provider


@pytest.fixture()
def configured(monkeypatch, tmp_path: Path) -> Path:
    """Point load_config() at a temp file selecting the fake provider."""
    config_file = tmp_path / "gitmentor.json"
    config_file.write_text(
        json.dumps({"ai_provider": "fake", "ai_model": "fake-model"}),
        encoding="utf-8",
    )
    monkeypatch.setattr(settings, "CONFIG_FILE_PATH", config_file)
    return config_file


@pytest.fixture()
def unconfigured(monkeypatch, tmp_path: Path) -> Path:
    """Point load_config() at a file that does not exist (no AI configured)."""
    config_file = tmp_path / "absent-gitmentor.json"
    monkeypatch.setattr(settings, "CONFIG_FILE_PATH", config_file)
    return config_file


@pytest.fixture()
def isolated_state(monkeypatch, tmp_path: Path) -> None:
    """Keep the opt-in shell hook state out of the developer's real home."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))


# =====================================================================
# Context projection
# =====================================================================
def test_projected_context_drops_noisy_snapshot_fields(repo: Path):
    raw = get_repository_snapshot(str(repo)).to_dict()
    # The full snapshot really does carry the noisy internals...
    assert "packfiles_and_storage" in raw
    assert "head_objects" in raw

    payload = build_projected_context("ask", "git status", target_path=str(repo))
    facts = payload["repository_facts"]

    # ...and the projection drops them everywhere they could appear.
    for field in OMITTED_FIELDS:
        assert field not in facts
        assert field not in payload["formatted_prompt"]

    assert facts["branch"] == "main"
    assert facts["working_tree_clean"] is True
    assert facts["repo_path"]


def test_every_intent_projects_a_minimal_field_set(repo: Path):
    snapshot = get_repository_snapshot(str(repo))

    for intent, fields in INTENT_SNAPSHOT_FIELDS.items():
        projected = project_snapshot(snapshot, intent)
        assert set(projected) == set(fields) - set(OMITTED_FIELDS), intent

    # `explain` is the most minimal narrative context; `why`/`ask` keep diffs.
    assert "diffs" not in project_snapshot(snapshot, "explain")
    assert "diffs" in project_snapshot(snapshot, "why")
    assert "diffs" in project_snapshot(snapshot, "ask")
    assert "packfiles_and_storage" not in project_snapshot(snapshot, "why")


def test_unknown_intent_falls_back_to_default_projection(repo: Path):
    snapshot = get_repository_snapshot(str(repo))
    assert project_snapshot(snapshot, "nonsense") == project_snapshot(snapshot, "ask")


def test_projected_context_embeds_deterministic_facts(repo: Path):
    payload = build_projected_context("why", "gitr why", target_path=str(repo))

    assert payload["intent"] == "why"
    diagnostics = payload["diagnostics"]
    assert diagnostics["state"] in {"Clean", "Modified", "Attention Needed", "Blocked"}
    for level in ("critical", "high", "warning", "info"):
        assert level in diagnostics["severity_counts"]
    assert diagnostics["state"] in payload["formatted_prompt"]
    assert "[DETERMINISTIC DIAGNOSTICS]" in payload["formatted_prompt"]
    assert "[REPOSITORY FACTS (PROJECTED)]" in payload["formatted_prompt"]


def test_simulate_context_embeds_simulation_report(repo: Path):
    from gitmentor.safety.simulator import simulate_command

    report = simulate_command(str(repo), "git reset --hard")
    payload = build_projected_context(
        "simulate",
        "git reset --hard",
        target_path=str(repo),
        simulation=report.to_dict(),
        include_diagnostics=False,
    )

    assert payload["diagnostics"] is None  # offline: no diagnostics recomputed
    assert "[BLAST-RADIUS SIMULATION]" in payload["formatted_prompt"]
    assert "packfiles_and_storage" not in payload["formatted_prompt"]
    assert report.risk_level in payload["formatted_prompt"]


# =====================================================================
# Live generate() wiring — ask / explain
# =====================================================================
def test_ask_sends_projected_prompt_and_renders_answer(repo: Path, configured, fake_provider):
    res = runner.invoke(app, ["ask", "How do I undo a commit?", "--path", str(repo)])
    assert res.exit_code == 0, res.output

    assert len(fake_provider.calls) == 1
    call = fake_provider.calls[0]
    assert "How do I undo a commit?" in call["prompt"]
    assert call["model"] == "fake-model"
    assert "packfiles_and_storage" not in call["prompt"]
    assert "head_objects" not in call["prompt"]
    # The provider's answer is rendered via Rich Markdown
    assert "git revert" in res.output


def test_ask_json_payload_contains_projected_context_and_response(
    repo: Path, configured, fake_provider
):
    res = runner.invoke(app, ["ask", "help me", "--path", str(repo), "--json"])
    assert res.exit_code == 0, res.output

    data = json.loads(res.output)
    assert data["intent"] == "ask"
    assert data["ai_response"] == NARRATION
    assert data["repository_facts"]["branch"] == "main"
    assert "packfiles_and_storage" not in data["repository_facts"]
    assert "head_objects" not in data["repository_facts"]


def test_ask_requires_configuration(repo: Path, unconfigured):
    res = runner.invoke(app, ["ask", "how do I rebase?", "--path", str(repo)])
    assert res.exit_code == 1
    assert "Configuration Required" in res.output


def test_explain_narrates_with_configured_provider(repo: Path, configured, fake_provider):
    res = runner.invoke(app, ["explain", "git pull --rebase", "--path", str(repo)])
    assert res.exit_code == 0, res.output

    assert len(fake_provider.calls) == 1
    prompt = fake_provider.calls[0]["prompt"]
    assert "git pull --rebase" in prompt
    assert "packfiles_and_storage" not in prompt
    assert "head_objects" not in prompt

    assert "Command Explanation" in res.output
    assert "git revert" in res.output  # LLM answer rendered
    assert "Tip: run `gitr config`" not in res.output


def test_explain_falls_back_to_deterministic_text_without_config(
    repo: Path, unconfigured, monkeypatch
):
    forbidden = Mock(side_effect=AssertionError("provider must not be touched"))
    monkeypatch.setattr(handlers, "get_provider", forbidden)

    res = runner.invoke(app, ["explain", "git pull --rebase", "--path", str(repo)])
    assert res.exit_code == 0, res.output
    assert "Command Explanation" in res.output
    assert "git pull --rebase" in res.output
    assert "Concept" in res.output
    assert "gitr doctor" in res.output
    forbidden.assert_not_called()


def test_explain_json_includes_payload_and_null_response(repo: Path, unconfigured):
    res = runner.invoke(app, ["explain", "git rebase", "--path", str(repo), "--json"])
    assert res.exit_code == 0, res.output

    data = json.loads(res.output)
    assert data["intent"] == "explain"
    assert data["ai_response"] is None
    assert "packfiles_and_storage" not in data["repository_facts"]
    assert "head_objects" not in data["repository_facts"]


# =====================================================================
# Optional --ai narration on why / simulate (deterministic by default)
# =====================================================================
def test_why_default_stays_deterministic_even_when_configured(
    repo: Path, configured, fake_provider, isolated_state
):
    res = runner.invoke(app, ["why", "--path", str(repo)])
    assert res.exit_code == 0, res.output
    assert fake_provider.calls == []
    assert "Why Report" in res.output or "Repository State" in res.output


def test_why_ai_flag_narrates_over_verified_facts(
    repo: Path, configured, fake_provider, isolated_state
):
    res = runner.invoke(app, ["why", "--path", str(repo), "--ai"])
    assert res.exit_code == 0, res.output

    assert len(fake_provider.calls) == 1
    prompt = fake_provider.calls[0]["prompt"]
    assert "[DETERMINISTIC DIAGNOSTICS]" in prompt
    assert "packfiles_and_storage" not in prompt
    assert "head_objects" not in prompt
    assert "git revert" in res.output  # Markdown narration rendered

    json_res = runner.invoke(app, ["why", "--path", str(repo), "--ai", "--json"])
    assert json_res.exit_code == 0, json_res.output
    data = json.loads(json_res.output)
    assert data["ai_narration"] == NARRATION
    assert "state" in data and "last_failure" in data  # contract keys intact


def test_why_without_ai_never_touches_the_provider(
    repo: Path, configured, monkeypatch, isolated_state
):
    forbidden = Mock(side_effect=AssertionError("provider must not be touched"))
    monkeypatch.setattr(handlers, "get_provider", forbidden)

    res = runner.invoke(app, ["why", "--path", str(repo), "--json"])
    assert res.exit_code == 0, res.output
    data = json.loads(res.output)
    assert "ai_narration" not in data
    forbidden.assert_not_called()


def test_simulate_default_stays_offline(repo: Path, configured, fake_provider):
    (repo / "file.txt").write_text("dirty\n", encoding="utf-8")
    res = runner.invoke(app, ["simulate", "git reset --hard", "--path", str(repo), "--json"])
    assert res.exit_code == 0, res.output

    assert fake_provider.calls == []
    data = json.loads(res.output)
    assert "ai_narration" not in data
    assert data["risk_level"] in {"safe", "low", "medium", "high", "critical"}


def test_simulate_ai_flag_narrates_over_simulation_report(repo: Path, configured, fake_provider):
    (repo / "file.txt").write_text("dirty\n", encoding="utf-8")
    res = runner.invoke(
        app, ["simulate", "git reset --hard", "--path", str(repo), "--ai", "--json"]
    )
    assert res.exit_code == 0, res.output

    data = json.loads(res.output)
    assert data["ai_narration"] == NARRATION
    assert data["risk_level"] in {"safe", "low", "medium", "high", "critical"}

    assert len(fake_provider.calls) == 1
    prompt = fake_provider.calls[0]["prompt"]
    assert "[BLAST-RADIUS SIMULATION]" in prompt
    assert "packfiles_and_storage" not in prompt
    assert "head_objects" not in prompt


def test_simulate_ai_flag_renders_narration_in_human_mode(
    repo: Path, configured, fake_provider
):
    (repo / "file.txt").write_text("dirty\n", encoding="utf-8")
    res = runner.invoke(app, ["simulate", "git reset --hard", "--path", str(repo), "--ai"])
    assert res.exit_code == 0, res.output
    assert len(fake_provider.calls) == 1
    assert "Simulation Narration" in res.output
    assert "git revert" in res.output


# =====================================================================
# Graceful error handling
# =====================================================================
def test_unknown_provider_gives_actionable_error(repo: Path, monkeypatch, tmp_path: Path):
    config_file = tmp_path / "gitmentor.json"
    config_file.write_text(
        json.dumps({"ai_provider": "nope", "ai_model": "m"}), encoding="utf-8"
    )
    monkeypatch.setattr(settings, "CONFIG_FILE_PATH", config_file)

    res = runner.invoke(app, ["ask", "hello", "--path", str(repo)])
    assert res.exit_code == 1
    assert "Unknown AI provider" in res.output
    assert "nope" in res.output
    assert "Available providers" in res.output


def test_provider_exception_is_reported_gracefully(
    repo: Path, monkeypatch, tmp_path: Path
):
    config_file = tmp_path / "gitmentor.json"
    config_file.write_text(
        json.dumps({"ai_provider": "fake", "ai_model": "fake-model"}), encoding="utf-8"
    )
    monkeypatch.setattr(settings, "CONFIG_FILE_PATH", config_file)
    monkeypatch.setitem(
        registry._PROVIDERS, "fake", FakeProvider(error=RuntimeError("connection refused"))
    )

    res = runner.invoke(app, ["ask", "hello", "--path", str(repo)])
    assert res.exit_code == 1
    assert "AI request failed" in res.output
    assert "connection refused" in res.output
    assert "gitr config" in res.output


def test_ai_flag_without_config_exits_with_panel(
    repo: Path, unconfigured, isolated_state
):
    res = runner.invoke(app, ["why", "--path", str(repo), "--ai"])
    assert res.exit_code == 1
    assert "Configuration Required" in res.output


def test_explain_on_invalid_repo_fails_cleanly(tmp_path: Path, unconfigured):
    plain = tmp_path / "plain"
    plain.mkdir()
    res = runner.invoke(app, ["explain", "git status", "--path", str(plain)])
    assert res.exit_code == 1
    assert "not a valid Git repository" in res.output
