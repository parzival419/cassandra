"""Identify game output records for a specific Farmer run."""

from __future__ import annotations

import re


def game_output_marker(prefix: str, run_id: str | None) -> str:
    """Build a marker safe to embed as a literal in an in-game script."""
    if run_id is None:
        return prefix
    if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", run_id) is None:
        raise ValueError("Run ID must be 1–64 ASCII letters, digits, underscores, or hyphens.")
    return f"{prefix}:{run_id}"


def latest_game_record(output: str, prefix: str, run_id: str | None) -> str:
    """Return the newest complete line matching the requested run marker."""
    marker = game_output_marker(prefix, run_id) + "|"
    for line in reversed(output.splitlines(keepends=True)):
        if line.lstrip().startswith(marker):
            if run_id is not None and not line.endswith(("\r", "\n")):
                return ""
            return line.strip()
    return ""
