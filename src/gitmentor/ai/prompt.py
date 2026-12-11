"""Intent-aware context projection and prompt assembly for GitMentor AI.

The LLM is a *narrator of verified facts*: it never receives the raw
``RepositorySnapshot``. Each intent (``why``, ``explain``, ``simulate``,
``ask``) maps to a minimal projection of snapshot fields — noisy internals
such as ``packfiles_and_storage`` and raw ``head_objects`` are excluded for
every intent — plus structured deterministic facts (a ``DiagnosticReport``,
the shell-hook ``last_failure``, or a ``SimulationReport``).
"""

from __future__ import annotations

import json
from typing import Any, Dict, Optional, Tuple

import git

from gitmentor.diagnostics.engine import DiagnosticReport, run_diagnostics
from gitmentor.git.snapshot import RepositorySnapshot, get_repository_snapshot

SYSTEM_PROMPT = (
    "You are GitMentor, an expert Git AI assistant. Your goal is to analyze the user's repository state, "
    "evaluate their intended command and concerns, and provide clear, safe, step-by-step guidance. "
    "Highlight any risks, potential data loss, or conflicts before suggesting execution."
)

# Snapshot fields that are never handed to the model, for any intent.
OMITTED_FIELDS: Tuple[str, ...] = ("packfiles_and_storage", "head_objects")

# Minimal RepositorySnapshot projection required per intent. Anything not
# listed here is simply not part of the prompt.
INTENT_SNAPSHOT_FIELDS: Dict[str, Tuple[str, ...]] = {
    "why": (
        "repo_path",
        "branch",
        "working_tree_clean",
        "remote_relationship",
        "local_base_branch",
        "operations_state",
        "diffs",
    ),
    "explain": (
        "repo_path",
        "branch",
        "working_tree_clean",
        "remote_relationship",
        "local_base_branch",
        "operations_state",
    ),
    "simulate": (
        "repo_path",
        "branch",
        "working_tree_clean",
        "remote_relationship",
        "operations_state",
    ),
    "ask": (
        "repo_path",
        "branch",
        "working_tree_clean",
        "remote_relationship",
        "local_base_branch",
        "operations_state",
        "diffs",
    ),
}

DEFAULT_INTENT = "ask"


def project_snapshot(
        snapshot: RepositorySnapshot,
        intent: str = DEFAULT_INTENT,
) -> Dict[str, Any]:
    """Project a repository snapshot down to the fields a given intent needs.

    ``OMITTED_FIELDS`` are dropped defensively even if the intent mapping
    changes later, so packfile inventory and raw object metadata can never
    leak into a prompt.
    """
    fields = INTENT_SNAPSHOT_FIELDS.get(intent, INTENT_SNAPSHOT_FIELDS[DEFAULT_INTENT])
    data = snapshot.to_dict()
    projected = {name: data[name] for name in fields if name in data}
    for name in OMITTED_FIELDS:
        projected.pop(name, None)
    return projected


def _json(value: Any) -> str:
    return json.dumps(value, indent=2, default=str)


def _format_prompt(
        intent: str,
        target_command: str,
        comment: Optional[str],
        facts: Dict[str, Any],
        diagnostics: Optional[Dict[str, Any]],
        last_failure: Optional[Dict[str, Any]],
        simulation: Optional[Dict[str, Any]],
        error: Optional[str],
) -> str:
    parts = [
        "[SYSTEM PROMPT]",
        SYSTEM_PROMPT,
        "",
        "[INTENT]",
        f"- Mode           : {intent}",
        f"- Target Command : {target_command}",
        f"- Developer Note : {comment or 'None provided'}",
        "",
        "[REPOSITORY FACTS (PROJECTED)]",
        _json(facts) if facts else "{}",
    ]

    if error:
        parts += ["", "[REPOSITORY ERROR]", error]

    if diagnostics:
        parts += [
            "",
            "[DETERMINISTIC DIAGNOSTICS]",
            f"- State           : {diagnostics.get('state', 'N/A')}",
            f"- Findings        : {_json(diagnostics.get('severity_counts', {}))}",
            f"- Summary         : {diagnostics.get('summary', 'N/A')}",
            f"- Diagnostics     : {_json(diagnostics.get('diagnostics', []))}",
            f"- Recommendations : {_json(diagnostics.get('recommendations', []))}",
            f"- Next Steps      : {_json(diagnostics.get('next_steps', []))}",
        ]

    if last_failure:
        parts += ["", "[CAPTURED GIT FAILURE]", _json(last_failure)]

    if simulation:
        parts += ["", "[BLAST-RADIUS SIMULATION]", _json(simulation)]

    return "\n".join(parts)


def build_projected_context(
        intent: str,
        target_command: str,
        comment: Optional[str] = None,
        target_path: str = ".",
        *,
        snapshot: Optional[RepositorySnapshot] = None,
        report: Optional[DiagnosticReport] = None,
        last_failure: Optional[Dict[str, Any]] = None,
        simulation: Optional[Dict[str, Any]] = None,
        include_diagnostics: bool = True,
) -> Dict[str, Any]:
    """Assemble a field-projected, fact-grounded prompt payload for one intent.

    Deterministic facts are embedded verbatim (``diagnostics``, ``last_failure``,
    ``simulation``); callers that already computed them (or that must stay
    offline, e.g. ``simulate``) pass them in directly instead of recomputing.
    """
    error: Optional[str] = None

    if snapshot is None:
        try:
            snapshot = get_repository_snapshot(target_path)
        except git.exc.InvalidGitRepositoryError:
            error = f"'{target_path}' is not a valid Git repository"
        except Exception as exc:  # permission errors, corrupt repo, ...
            error = str(exc)

    facts: Dict[str, Any] = {}
    if snapshot is not None:
        facts = project_snapshot(snapshot, intent)

    if report is None and include_diagnostics and snapshot is not None:
        try:
            report = run_diagnostics(snapshot)
        except Exception as exc:
            error = error or str(exc)

    diagnostics = report.to_dict() if report is not None else None

    return {
        "intent": intent,
        "system_prompt": SYSTEM_PROMPT,
        "intended_command": target_command,
        "user_comment": comment,
        "repository_facts": facts,
        "diagnostics": diagnostics,
        "last_failure": last_failure,
        "simulation": simulation,
        "error": error,
        "formatted_prompt": _format_prompt(
            intent=intent,
            target_command=target_command,
            comment=comment,
            facts=facts,
            diagnostics=diagnostics,
            last_failure=last_failure,
            simulation=simulation,
            error=error,
        ),
    }
