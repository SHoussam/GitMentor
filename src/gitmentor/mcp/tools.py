"""Pure, strictly read-only JSON-serializable tool wrappers for external AI agents and MCP hosts.

Exposes deterministic repository diagnostics (`gitr_doctor`), failure diagnosis (`gitr_why`),
and blast-radius simulation (`gitr_simulate`). Never executes destructive Git commands.
"""

from __future__ import annotations

from typing import Any, Dict, List

import git

from gitmentor.cli import hooks
from gitmentor.diagnostics import error_rules
from gitmentor.diagnostics.engine import run_diagnostics
from gitmentor.git.snapshot import get_repository_snapshot
from gitmentor.safety.simulator import simulate_command


def gitr_doctor(repo_path: str = ".", reflog_count: int = 5) -> Dict[str, Any]:
    """Read-only repository diagnostic report matching `gitr doctor --json`."""
    try:
        snapshot = get_repository_snapshot(repo_path, reflog_count=reflog_count)
    except git.exc.InvalidGitRepositoryError:
        return {"error": f"'{repo_path}' is not a valid Git repository"}

    report = run_diagnostics(snapshot)
    payload = snapshot.to_dict()
    payload.update(
        {
            "state": report.state,
            "severity_counts": dict(report.severity_counts),
            "diagnostics": [d.to_dict() for d in report.diagnostics],
            "checks": [c.to_dict() for c in report.checks],
            "recommendations": list(report.recommendations),
            "next_steps": list(report.next_steps),
            "execution_time_ms": report.execution_time_ms,
            "summary": report.summary,
        }
    )
    return payload


def gitr_why(repo_path: str = ".") -> Dict[str, Any]:
    """Read-only active issue & last-failure diagnosis matching `gitr why --json`."""
    try:
        snapshot = get_repository_snapshot(repo_path)
    except git.exc.InvalidGitRepositoryError:
        return {"error": f"'{repo_path}' is not a valid Git repository"}

    report = run_diagnostics(snapshot)
    last_error = hooks.load_last_error(repo=snapshot.repo_path)
    if last_error is not None:
        failure = error_rules.explain_failure(last_error.get("stderr", ""), snapshot)
        failure["command"] = last_error.get("command")
        failure["exit_code"] = last_error.get("exit_code")
        failure["timestamp"] = last_error.get("timestamp")
    else:
        failure = None

    payload = report.to_dict()
    payload["last_failure"] = failure
    return payload


def gitr_simulate(command: str, repo_path: str = ".") -> Dict[str, Any]:
    """Read-only deterministic blast-radius report matching `gitr simulate <cmd> --json`."""
    try:
        report = simulate_command(repo_path, command)
    except git.exc.InvalidGitRepositoryError:
        return {"error": f"'{repo_path}' is not a valid Git repository"}
    except ValueError as exc:
        return {"error": str(exc)}

    return report.to_dict()


TOOL_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "name": "gitr_doctor",
        "description": (
            "Read-only deterministic repository diagnostics: state label, severity counts, "
            "checks, working tree status, and remote sync relationship."
        ),
        "read_only": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "repo_path": {
                    "type": "string",
                    "default": ".",
                    "description": "Path to the target Git repository.",
                },
                "reflog_count": {
                    "type": "integer",
                    "default": 5,
                    "description": "Number of recent reflog entries to include.",
                },
            },
        },
    },
    {
        "name": "gitr_why",
        "description": (
            "Read-only explanation of active repository issues and the last captured failed "
            "Git command matched against deterministic error rules."
        ),
        "read_only": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "repo_path": {
                    "type": "string",
                    "default": ".",
                    "description": "Path to the target Git repository.",
                },
            },
        },
    },
    {
        "name": "gitr_simulate",
        "description": (
            "Read-only deterministic blast-radius simulator for destructive Git commands "
            "(reset --hard, clean, push --force, branch -D, stash drop/clear, checkout/restore/switch)."
        ),
        "read_only": True,
        "input_schema": {
            "type": "object",
            "required": ["command"],
            "properties": {
                "command": {
                    "type": "string",
                    "description": "Git command to simulate (e.g. 'git reset --hard HEAD~1').",
                },
                "repo_path": {
                    "type": "string",
                    "default": ".",
                    "description": "Path to the target Git repository.",
                },
            },
        },
    },
]
