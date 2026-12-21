from __future__ import annotations

import os
from pathlib import Path

HARNESSES = ("pi", "gentle-shell")


def harness() -> str:
    """Which launcher resumes sessions: `pi` (default) or `gentle-shell`.

    PI_SESSIONS_HARNESS selects it; an unknown value falls back to pi so a
    typo never hides the sessions.
    """
    value = os.environ.get("PI_SESSIONS_HARNESS", "").strip().lower()
    return value if value in HARNESSES else "pi"


def gentle_shell_home() -> Path:
    """The Gentle Shell isolated agent home, the way Gentle Shell resolves it."""
    home = os.environ.get("GENTLE_SHELL_HOME", "").strip()
    if home:
        return Path(home).expanduser()
    return Path.home() / ".gentle-shell" / "agent"