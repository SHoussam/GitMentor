"""Deterministic blast-radius simulator using native Git plumbing and dry-runs.

The implementation is split into focused modules — one per destructive Git
verb plus the TOCTOU fingerprint code — and the public names are re-exported
here so existing imports keep working unchanged::

    from gitmentor.safety.simulator import simulate_command, compute_state_fingerprint
"""

from __future__ import annotations

from gitmentor.safety.simulator.dispatch import simulate_command
from gitmentor.safety.simulator.fingerprint import compute_state_fingerprint

__all__ = [
    "compute_state_fingerprint",
    "simulate_command",
]
