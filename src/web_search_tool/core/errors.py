"""Exception hierarchy for web-search-tool.

Every error carries the ``exit_code`` the CLI should return, so the global
handler in :mod:`web_search_tool.cli.main` can map any raised error to a
deterministic process exit code without a lookup table.
"""

from web_search_tool.core.exit_codes import ExitCode


class WebSearchError(Exception):
    """Carries the process exit code the CLI returns when this error escapes."""

    exit_code: int = ExitCode.GENERAL_ERROR

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class ConfigError(WebSearchError):
    """Malformed config file or a SKIP/credential conflict at launch."""

    exit_code: int = ExitCode.CONFIG_ERROR


class CredentialError(ConfigError):
    """A required provider API key is missing (and not explicitly SKIPped)."""

    exit_code: int = ExitCode.CONFIG_ERROR


class UsageError(WebSearchError):
    """Caller supplied invalid arguments (e.g. an unknown provider name)."""

    exit_code: int = ExitCode.USAGE_ERROR


class ProviderError(WebSearchError):
    """An upstream provider SDK or its network call failed."""

    exit_code: int = ExitCode.NETWORK_ERROR


class EmptyResultError(WebSearchError):
    """A search or vertical returned no usable results."""

    exit_code: int = ExitCode.NOT_FOUND


class FetchChainExhaustedError(WebSearchError):
    """Every converter in the fetch cascade failed for a URL (escalation)."""

    exit_code: int = ExitCode.INPUT_ERROR


class TimeoutError(WebSearchError):  # noqa: A001 (deliberately shadows builtin within package)
    """A bounded operation (e.g. research --wait) exceeded its deadline."""

    exit_code: int = ExitCode.TIMEOUT
