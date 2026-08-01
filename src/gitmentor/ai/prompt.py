import json
from typing import Dict, Any, Optional
from gitmentor.git.gitr import get_gitr_schema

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
    Bundles intended command, developer comment, and repository state into a structured AI payload.
    """
    # Fetch the schema using the function from your image
    data = get_gitr_schema(target_path)

    # Format the text prompt for direct LLM consumption
    comment_text = f"- Developer Note   : {comment}" if comment else "- Developer Note   : None provided"
    formatted_prompt = (
        f"[SYSTEM PROMPT]\n"
        f"{SYSTEM_PROMPT}\n\n"
        f"[CONTEXT & INTENT]\n"
        f"- Intended Command: {target_command}\n"
        f"{comment_text}\n\n"
        f"[REPOSITORY DIAGNOSTIC DATA]\n"
        f"{json.dumps(data, indent=2)}"
    )

    return {
        "system_prompt": SYSTEM_PROMPT,
        "intended_command": target_command,
        "user_comment": comment,
        "repository_state": data,
        "formatted_prompt": formatted_prompt
    }