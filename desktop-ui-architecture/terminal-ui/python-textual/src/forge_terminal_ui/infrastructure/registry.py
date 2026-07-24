from __future__ import annotations

from pathlib import Path

from forge_terminal_ui.domain.models import PreferenceTarget


def configured_targets() -> tuple[PreferenceTarget, ...]:
    """Return the stable target registry used by both fixture and host modes."""
    return (
        PreferenceTarget("claude-code", "Claude Code", Path("~/.claude/CLAUDE.md")),
        PreferenceTarget("opencode", "OpenCode", Path("~/.config/opencode/AGENTS.md")),
    )
