"""Output format selection and TTY auto-detection.

Default surface depends on where stdout points: a human-readable table at a
TTY, machine-readable JSON when piped. An explicit ``--format`` always wins.
"""

from __future__ import annotations

import sys
from enum import StrEnum


class OutputFormat(StrEnum):
    TABLE = "table"
    JSON = "json"


def detect_tty() -> bool:
    """True when stdout is an interactive terminal."""
    return sys.stdout.isatty()


def resolve_format(format_flag: str | None) -> str:
    """Resolve the effective format: explicit flag, else table at TTY / JSON piped."""
    if format_flag is not None:
        return format_flag
    return OutputFormat.TABLE if detect_tty() else OutputFormat.JSON
