"""Thin, strictly read-only MCP / Agent JSON context adapter for GitMentor."""

from gitmentor.mcp.tools import (
    TOOL_DEFINITIONS,
    gitr_doctor,
    gitr_simulate,
    gitr_why,
)

__all__ = [
    "TOOL_DEFINITIONS",
    "gitr_doctor",
    "gitr_simulate",
    "gitr_why",
]
