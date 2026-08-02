"""Diagnostics engine and pluggable repository health checks for Git Mentor AI."""

from gitmentor.diagnostics.checks import (
    CheckStatus,
    Diagnostic,
    CheckResult,
    BaseDiagnosticCheck,
    CheckRegistry,
)
from gitmentor.diagnostics.engine import (
    DiagnosticReport,
    run_diagnostics,
)

__all__ = [
    "CheckStatus",
    "Diagnostic",
    "CheckResult",
    "BaseDiagnosticCheck",
    "CheckRegistry",
    "DiagnosticReport",
    "run_diagnostics",
]
