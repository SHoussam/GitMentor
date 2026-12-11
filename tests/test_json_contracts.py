"""Schema-contract tests for `gitr doctor --json`, `gitr why --json`,
`gitr simulate "<cmd>" --json`, and the read-only MCP adapter (`src/gitmentor/mcp/tools.py`).
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any, Dict

from typer.testing import CliRunner

from gitmentor.cli import hooks
from gitmentor.cli.commands import app
from gitmentor.mcp.tools import (
    TOOL_DEFINITIONS,
    gitr_doctor,
    gitr_simulate,
    gitr_why,
)

runner = CliRunner()


def _init_repo(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-b", "main"], cwd=str(path), check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "t@gitmentor.dev"], cwd=str(path), check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=str(path), check=True, capture_output=True)
    (path / "file.txt").write_text("hello\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=str(path), check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=str(path), check=True, capture_output=True)
    return path


def _assert_doctor_contract(data: Dict[str, Any]) -> None:
    required_types = {
        "repo_path": str,
        "branch": str,
        "working_tree_clean": bool,
        "remote_relationship": dict,
        "operations_state": dict,
        "diffs": dict,
        "state": str,
        "severity_counts": dict,
        "diagnostics": list,
        "checks": list,
        "recommendations": list,
        "next_steps": list,
        "execution_time_ms": (int, float),
        "summary": str,
    }
    for key, expected_type in required_types.items():
        assert key in data, f"Missing required doctor key: {key}"
        assert isinstance(data[key], expected_type), f"Key {key!r} expected {expected_type}, got {type(data[key])}"

    assert data["state"] in {"Clean", "Modified", "Attention Needed", "Blocked"}
    for level in ("critical", "high", "warning", "info"):
        assert level in data["severity_counts"]
        assert isinstance(data["severity_counts"][level], int)

    assert "health_score" not in data
    assert "risk_level" not in data


def _assert_why_contract(data: Dict[str, Any]) -> None:
    required_types = {
        "state": str,
        "severity_counts": dict,
        "checks": list,
        "diagnostics": list,
        "recommendations": list,
        "next_steps": list,
        "execution_time_ms": (int, float),
        "summary": str,
    }
    for key, expected_type in required_types.items():
        assert key in data, f"Missing required why key: {key}"
        assert isinstance(data[key], expected_type), f"Key {key!r} expected {expected_type}, got {type(data[key])}"

    assert "last_failure" in data
    assert data["last_failure"] is None or isinstance(data["last_failure"], dict)
    if isinstance(data["last_failure"], dict):
        assert isinstance(data["last_failure"]["matched"], bool)
        assert "stderr" in data["last_failure"]
        assert "repository_facts" in data["last_failure"]
        assert isinstance(data["last_failure"]["repository_facts"], dict)


def _assert_simulate_contract(data: Dict[str, Any]) -> None:
    required_types = {
        "repo_path": str,
        "command": str,
        "verb": str,
        "is_destructive": bool,
        "risk_level": str,
        "fingerprint": dict,
        "predicted_losses": list,
        "lost_files": list,
        "lost_commits": list,
        "affected_refs": list,
        "irreversible_count": int,
        "reflog_recoverable_count": int,
        "summary": str,
        "safer_alternatives": list,
        "warnings": list,
        "notes": list,
    }
    for key, expected_type in required_types.items():
        assert key in data, f"Missing required simulate key: {key}"
        assert isinstance(data[key], expected_type), f"Key {key!r} expected {expected_type}, got {type(data[key])}"

    assert data["risk_level"] in {"safe", "low", "medium", "high", "critical"}
    fp = data["fingerprint"]
    for fp_key in ("head_oid", "index_tree_oid", "status_hash", "digest"):
        assert fp_key in fp and isinstance(fp[fp_key], str) and len(fp[fp_key]) > 0

    for loss in data["predicted_losses"]:
        assert isinstance(loss["kind"], str)
        assert isinstance(loss["target"], str)
        assert loss["recovery"] in {"irreversible", "recoverable_via_reflog"}
        assert isinstance(loss["detail"], str)


# =====================================================================
# CLI --json Contract Tests
# =====================================================================
def test_cli_doctor_json_contract(tmp_path: Path):
    repo = _init_repo(tmp_path / "doctor_contract")
    res = runner.invoke(app, ["doctor", str(repo), "--json"])
    assert res.exit_code == 0, res.output
    data = json.loads(res.output)
    _assert_doctor_contract(data)


def test_cli_why_json_contract(tmp_path: Path, monkeypatch):
    repo = _init_repo(tmp_path / "why_contract")
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))

    res = runner.invoke(app, ["why", "--path", str(repo), "--json"])
    assert res.exit_code == 0, res.output
    data = json.loads(res.output)
    _assert_why_contract(data)
    assert data["last_failure"] is None

    # Record a failure and re-verify contract with populated last_failure
    hooks.record_failure(
        command="git push",
        exit_code=1,
        cwd=str(repo),
        stderr_text="! [rejected] main -> main (non-fast-forward)\n",
    )
    res2 = runner.invoke(app, ["why", "--path", str(repo), "--json"])
    assert res2.exit_code == 0, res2.output
    data2 = json.loads(res2.output)
    _assert_why_contract(data2)
    assert data2["last_failure"]["matched"] is True


def test_cli_simulate_json_contract(tmp_path: Path):
    repo = _init_repo(tmp_path / "sim_contract")
    (repo / "file.txt").write_text("modified\n", encoding="utf-8")

    res = runner.invoke(app, ["simulate", "git reset --hard", "--path", str(repo), "--json"])
    assert res.exit_code == 0, res.output
    data = json.loads(res.output)
    _assert_simulate_contract(data)
    assert data["is_destructive"] is True
    assert "file.txt" in data["lost_files"]


# =====================================================================
# MCP / Agent Read-Only Adapter Contract Tests
# =====================================================================
def test_mcp_adapters_match_json_contracts_and_are_serializable(tmp_path: Path, monkeypatch):
    repo = _init_repo(tmp_path / "mcp_repo")
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    (repo / "file.txt").write_text("dirty\n", encoding="utf-8")

    doc = gitr_doctor(str(repo))
    why = gitr_why(str(repo))
    sim = gitr_simulate("git reset --hard", str(repo))

    # Must be strictly JSON-serializable
    json.dumps(doc)
    json.dumps(why)
    json.dumps(sim)

    _assert_doctor_contract(doc)
    _assert_why_contract(why)
    _assert_simulate_contract(sim)

    # Confirm strictly read-only: dirty file still intact after simulate
    assert (repo / "file.txt").read_text(encoding="utf-8") == "dirty\n"


def test_mcp_adapters_handle_invalid_repo_gracefully(tmp_path: Path):
    not_a_repo = tmp_path / "plain_dir"
    not_a_repo.mkdir()

    for payload in (
        gitr_doctor(str(not_a_repo)),
        gitr_why(str(not_a_repo)),
        gitr_simulate("git reset --hard", str(not_a_repo)),
    ):
        assert "error" in payload and isinstance(payload["error"], str)
        json.dumps(payload)


def test_mcp_tool_definitions_are_strictly_read_only():
    names = {t["name"] for t in TOOL_DEFINITIONS}
    assert names == {"gitr_doctor", "gitr_why", "gitr_simulate"}
    for tool in TOOL_DEFINITIONS:
        assert tool["read_only"] is True
        assert isinstance(tool["description"], str) and tool["description"]
        assert tool["input_schema"]["type"] == "object"
