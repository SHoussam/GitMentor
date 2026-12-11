"""Deterministic parser for Git command strings."""

from __future__ import annotations

import shlex
from typing import Dict, List, Optional, Tuple

from gitmentor.safety.models import ParsedGitCommand

# Global git flags that consume a following argument token before the verb.
_GLOBAL_VALUE_FLAGS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}

# Per-verb flags that consume a following argument token.
_VERB_VALUE_FLAGS: Dict[str, set[str]] = {
    "clean": {"-e", "--exclude"},
    "push": {"--repo", "--receive-pack", "--exec", "-o", "--push-option"},
    "restore": {"-s", "--source"},
    "checkout": {"-b", "-B", "--orphan", "-t", "--track"},
    "switch": {"-c", "-C", "--orphan", "-t", "--track"},
    "branch": {"-m", "-M", "-c", "-C", "-u", "--set-upstream-to"},
}

_STASH_SUBCOMMANDS = {
    "push",
    "save",
    "list",
    "show",
    "drop",
    "pop",
    "apply",
    "branch",
    "clear",
    "create",
    "store",
}


def _strip_global_options(tokens: List[str]) -> Tuple[List[str], int]:
    """Advance past leading `git` binary name and any global git flags."""
    idx = 0
    if tokens and tokens[0] in ("git", "git.exe"):
        idx = 1

    while idx < len(tokens):
        tok = tokens[idx]
        if tok in _GLOBAL_VALUE_FLAGS:
            idx += 2
            continue
        if any(tok.startswith(prefix + "=") for prefix in _GLOBAL_VALUE_FLAGS):
            idx += 1
            continue
        if tok.startswith("-"):
            idx += 1
            continue
        break
    return tokens, idx


def _parse_verb_args(
    verb: str, rest: List[str]
) -> Tuple[List[str], Dict[str, List[str]], List[str], List[str]]:
    """Split verb arguments into flags, flag values, positionals, and pathspecs."""
    flags: List[str] = []
    flag_values: Dict[str, List[str]] = {}
    positionals: List[str] = []
    pathspecs: List[str] = []

    value_flags = _VERB_VALUE_FLAGS.get(verb, set())
    after_double_dash = False
    i = 0

    while i < len(rest):
        tok = rest[i]
        if after_double_dash:
            pathspecs.append(tok)
            i += 1
            continue

        if tok == "--":
            after_double_dash = True
            i += 1
            continue

        if tok.startswith("--"):
            if "=" in tok:
                name, val = tok.split("=", 1)
                flags.append(name)
                flag_values.setdefault(name, []).append(val)
            elif tok in value_flags and i + 1 < len(rest):
                flags.append(tok)
                flag_values.setdefault(tok, []).append(rest[i + 1])
                i += 1
            else:
                flags.append(tok)
            i += 1
            continue

        if tok.startswith("-") and len(tok) > 1:
            if tok in value_flags and i + 1 < len(rest):
                flags.append(tok)
                flag_values.setdefault(tok, []).append(rest[i + 1])
                i += 1
                continue
            # Expand combined short flags like -fd, -fdx, -ff, -Df
            for ch in tok[1:]:
                flags.append(f"-{ch}")
            i += 1
            continue

        positionals.append(tok)
        i += 1

    return flags, flag_values, positionals, pathspecs


def _classify_destructiveness(
    verb: str,
    subcommand: Optional[str],
    flags: List[str],
    positionals: List[str],
    pathspecs: List[str],
) -> Tuple[bool, Optional[str]]:
    """Classify whether a parsed git command falls into a known destructive category."""
    flag_set = set(flags)

    if verb == "reset":
        if "--hard" in flag_set or "--merge" in flag_set:
            return True, "reset_hard"
        return False, None

    if verb == "clean":
        if "-n" in flag_set or "--dry-run" in flag_set:
            return False, None
        if "-f" in flag_set or "--force" in flag_set:
            return True, "clean"
        return False, None

    if verb == "push":
        if "--dry-run" in flag_set or "-n" in flag_set:
            return False, None
        has_force_flag = bool(
            flag_set & {"-f", "--force", "--force-with-lease", "--force-if-includes"}
        )
        has_plus_refspec = any(p.startswith("+") for p in positionals)
        has_delete = bool(flag_set & {"-d", "--delete"}) or any(
            p.startswith(":") for p in positionals
        )
        if has_force_flag or has_plus_refspec or has_delete:
            return True, "push_force"
        return False, None

    if verb == "branch":
        if "-D" in flag_set or (
            bool(flag_set & {"-d", "--delete"}) and bool(flag_set & {"-f", "--force"})
        ):
            return True, "branch_delete"
        return False, None

    if verb == "stash":
        if subcommand in ("drop", "clear"):
            return True, "stash_drop"
        return False, None

    if verb == "checkout":
        if "-f" in flag_set or "--force" in flag_set:
            return True, "checkout_overwrite"
        if pathspecs or "." in positionals:
            return True, "checkout_overwrite"
        # `git checkout <file>` or `git checkout <ref> <file>` can overwrite tracked files;
        # simulator inspects live repo state to confirm exact impact.
        if positionals and not (flag_set & {"-b", "-B", "--orphan"}):
            return True, "checkout_overwrite"
        return False, None

    if verb == "restore":
        staged_only = bool(flag_set & {"-S", "--staged"}) and not bool(
            flag_set & {"-W", "--worktree"}
        )
        if staged_only:
            return False, None
        return True, "checkout_overwrite"

    if verb == "switch":
        if flag_set & {"-f", "--force", "--discard-changes"}:
            return True, "checkout_overwrite"
        # Dirty switch is inspected by simulator against live working tree state.
        return True, "checkout_overwrite"

    return False, None


def parse_git_command(command: str) -> ParsedGitCommand:
    """Parse a Git command string into a structured ParsedGitCommand.

    Accepts commands with or without a leading `git` token (e.g. both
    `"git reset --hard HEAD~1"` and `"reset --hard HEAD~1"`).
    """
    raw = (command or "").strip()
    if not raw:
        raise ValueError("Command string cannot be empty.")

    try:
        tokens = shlex.split(raw)
    except ValueError as exc:
        raise ValueError(f"Malformed command syntax: {exc}") from exc

    if not tokens:
        raise ValueError("Command string cannot be empty.")

    _, verb_idx = _strip_global_options(tokens)
    if verb_idx >= len(tokens):
        raise ValueError(f"No Git subcommand found in: {raw!r}")

    verb = tokens[verb_idx].lower()
    rest = tokens[verb_idx + 1 :]

    subcommand: Optional[str] = None
    if verb == "stash" and rest and not rest[0].startswith("-") and rest[0].lower() in _STASH_SUBCOMMANDS:
        subcommand = rest[0].lower()
        rest = rest[1:]

    flags, flag_values, positionals, pathspecs = _parse_verb_args(verb, rest)
    is_destructive, category = _classify_destructiveness(
        verb=verb,
        subcommand=subcommand,
        flags=flags,
        positionals=positionals,
        pathspecs=pathspecs,
    )

    argv = tokens if tokens[0] in ("git", "git.exe") else ["git", *tokens]

    return ParsedGitCommand(
        raw=raw,
        argv=argv,
        verb=verb,
        subcommand=subcommand,
        flags=flags,
        flag_values=flag_values,
        positionals=positionals,
        pathspecs=pathspecs,
        is_destructive=is_destructive,
        destructive_category=category,
    )
