"""Deterministic exit codes for web-search-tool.

Values are stable integers so scripts and agents can branch on them.
Exit codes follow Unix conventions and the CODE-PY-CLI-001 pattern.
"""

from enum import IntEnum


class ExitCode(IntEnum):
    SUCCESS = 0
    GENERAL_ERROR = 1
    USAGE_ERROR = 2
    # Bad input or a fetch cascade that exhausted every converter (escalation).
    INPUT_ERROR = 3
    # A search/fetch that returned zero usable results.
    NOT_FOUND = 4
    # Network failures and upstream provider errors.
    NETWORK_ERROR = 5
    TIMEOUT = 6
    CONFIG_ERROR = 7
