"""Every error subclass must carry the correct deterministic exit code."""

import pytest

from web_search_tool.core.errors import (
    ConfigError,
    CredentialError,
    EmptyResultError,
    FetchChainExhaustedError,
    ProviderError,
    TimeoutError,
    UsageError,
    WebSearchError,
)
from web_search_tool.core.exit_codes import ExitCode

_EXPECTED = [
    (WebSearchError, ExitCode.GENERAL_ERROR),
    (ConfigError, ExitCode.CONFIG_ERROR),
    (CredentialError, ExitCode.CONFIG_ERROR),
    (UsageError, ExitCode.USAGE_ERROR),
    (ProviderError, ExitCode.NETWORK_ERROR),
    (EmptyResultError, ExitCode.NOT_FOUND),
    (FetchChainExhaustedError, ExitCode.INPUT_ERROR),
    (TimeoutError, ExitCode.TIMEOUT),
]


@pytest.mark.parametrize(("error_cls", "expected"), _EXPECTED)
def test_error_carries_exit_code(error_cls, expected):
    err = error_cls("boom")
    assert err.exit_code == expected
    assert err.message == "boom"


def test_no_known_error_falls_through_to_bare_general():
    # Only the base class may use GENERAL_ERROR; every concrete category is mapped.
    concrete = [cls for cls, _ in _EXPECTED if cls is not WebSearchError]
    assert all(c("x").exit_code != ExitCode.GENERAL_ERROR for c in concrete)


def test_credential_is_a_config_error():
    assert issubclass(CredentialError, ConfigError)
