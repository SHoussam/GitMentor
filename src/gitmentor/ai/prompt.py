import json
from typing import Dict, Any, Optional
from gitmentor.git.snapshot import get_repository_snapshot
from gitmentor.diagnostics.engine import run_diagnostics

SYSTEM_PROMPT = (
    "You are GitMentor, an expert Git AI assistant. Your goal is to analyze the user's repository state, "
    "evaluate their intended command and concerns, and provide clear, safe, step-by-step guidance. "
    "Highlight any risks, potential data loss, or conflicts before suggesting execution."
)


def build_ai_prompt(
        target_command: str,
        comment: Optional[str],
        target_path: str = ".",
) -> Dict[str, Any]:
    """
    Bundles intended command, developer comment, repository snapshot, and structured diagnostics into an AI prompt payload.
    """
    try:
        snapshot = get_repository_snapshot(target_path)
        report = run_diagnostics(snapshot)
        snapshot_dict = snapshot.to_dict()
        report_dict = report.to_dict()
    except Exception as e:
        snapshot_dict = {"error": str(e)}
        report_dict = {}

    comment_text = f"- Developer Note   : {comment}" if comment else "- Developer Note   : None provided"
    
    formatted_prompt = (
        f"[SYSTEM PROMPT]\n"
        f"{SYSTEM_PROMPT}\n\n"
        f"[CONTEXT & INTENT]\n"
        f"- Intended Command: {target_command}\n"
        f"{comment_text}\n\n"
        f"[REPOSITORY HEALTH DIAGNOSTICS]\n"
        f"- Health Score : {report_dict.get('health_score', 'N/A')}/100\n"
        f"- Risk Level   : {report_dict.get('risk_level', 'N/A')}\n"
        f"- Summary      : {report_dict.get('summary', 'N/A')}\n"
        f"- Diagnostics  : {json.dumps(report_dict.get('diagnostics', []), indent=2)}\n\n"
        f"[REPOSITORY REPOSITORY SNAPSHOT]\n"
        f"{json.dumps(snapshot_dict, indent=2)}"
    )

    return {
        "system_prompt": SYSTEM_PROMPT,
        "intended_command": target_command,
        "user_comment": comment,
        "health_score": report_dict.get("health_score"),
        "risk_level": report_dict.get("risk_level"),
        "diagnostics": report_dict.get("diagnostics", []),
        "repository_state": snapshot_dict,
        "formatted_prompt": formatted_prompt
    }