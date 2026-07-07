"""Observability: structured logging to stderr, conditional Sentry, key redaction.

Logs always go to stderr so stdout stays clean for pipeable data output. A
redaction processor scrubs provider API key values out of every log event so
secrets never reach the console, log files, or Sentry breadcrumbs.
"""

from __future__ import annotations

import logging
import os
import sys
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any

import structlog

if TYPE_CHECKING:
    from collections.abc import Iterator

    from structlog.types import EventDict

# Env var names of the three provider keys whose values must never be logged.
_SECRET_ENV_VARS: tuple[str, ...] = (
    "TAVILY_API_KEY",
    "FIRECRAWL_API_KEY",
    "SERPAPI_API_KEY",
)

_REDACTED = "***REDACTED***"

_LOG_LEVELS: dict[str, int] = {
    "debug": logging.DEBUG,
    "info": logging.INFO,
    "warning": logging.WARNING,
    "error": logging.ERROR,
    "critical": logging.CRITICAL,
}

# Set true once setup_sentry initializes the SDK. Gates the tracing helpers so
# they stay a zero-cost no-op — and never import sentry_sdk — when disabled.
_sentry_enabled = False


def _current_secrets() -> list[str]:
    """Collect the non-empty, non-SKIP key values to redact, longest first.

    Longest-first ordering means an embedded key is masked before any value it
    is a substring of, avoiding partial leaks.
    """
    secrets = [
        value
        for name in _SECRET_ENV_VARS
        if (value := os.environ.get(name, "")) and value != "SKIP"
    ]
    return sorted(secrets, key=len, reverse=True)


def _redact(value: str, secrets: list[str]) -> str:
    for secret in secrets:
        if secret in value:
            value = value.replace(secret, _REDACTED)
    return value


def _config_secrets() -> list[str]:
    """Collect provider key values resolved from config (covers TOML-only keys).

    Building settings applies the full precedence chain, so a key present only in
    the ``[keys]`` table — never exported to the environment — is captured too.
    Redaction must never itself raise or leak config internals, so any failure to
    load settings is swallowed and yields no secrets (env redaction still applies).
    """
    from web_search_tool.core.config import (  # noqa: PLC0415 (deferred: avoids import cycle, only needed on the error path)
        SKIP,
        WebSearchSettings,
    )

    try:
        settings = WebSearchSettings()
    except Exception:  # noqa: BLE001 (redaction is a safety wrapper: fall back to env-only, never crash the error handler)
        return []
    return [
        value
        for value in (
            settings.tavily_api_key,
            settings.firecrawl_api_key,
            settings.serpapi_api_key,
        )
        if value and value != SKIP
    ]


def sanitize_error(message: str) -> str:
    """Redact every configured provider key value from a user-facing ``message``.

    Covers keys from both the environment and the TOML config file, so a secret
    that surfaces in a raw exception string (e.g. a request URL carrying
    ``?api_key=...``) is masked before it reaches the console. Secrets are sorted
    longest-first so an embedded key is replaced before any value it is a
    substring of.
    """
    secrets = sorted(
        set(_current_secrets()) | set(_config_secrets()), key=len, reverse=True
    )
    return _redact(message, secrets)


def redact_secrets(_logger: Any, _method: str, event_dict: EventDict) -> EventDict:
    """structlog processor that masks API key values anywhere in the event."""
    secrets = _current_secrets()
    if not secrets:
        return event_dict
    for key, value in event_dict.items():
        if isinstance(value, str):
            event_dict[key] = _redact(value, secrets)
    return event_dict


def setup_logging(verbose: bool = False) -> None:
    """Configure structlog to render to stderr with secret redaction applied."""
    log_level = "debug" if verbose else "info"
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            redact_secrets,
            structlog.dev.ConsoleRenderer(colors=sys.stderr.isatty()),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(_LOG_LEVELS[log_level]),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(file=sys.stderr),
        cache_logger_on_first_use=False,
    )


def get_logger(name: str | None = None) -> Any:
    """Return a structlog logger, optionally bound with a ``logger`` name.

    Call only after :func:`setup_logging`, never at module import time.
    """
    logger = structlog.get_logger()
    return logger.bind(logger=name) if name else logger


def setup_sentry(
    dsn: str | None,
    environment: str = "local",
    traces_sample_rate: float = 1.0,
) -> None:
    """Initialize Sentry from resolved settings; a no-op when ``dsn`` is falsy.

    ``dsn``/``environment``/``traces_sample_rate`` come from ``WebSearchSettings``
    (flag > env > config > default). Performance tracing is enabled at the given
    sample rate and outbound httpx calls are auto-instrumented as spans.
    """
    global _sentry_enabled
    if not dsn:
        return

    import sentry_sdk  # noqa: PLC0415 (deferred so the import cost is paid only when enabled)
    from sentry_sdk.integrations.httpx import HttpxIntegration  # noqa: PLC0415

    from web_search_tool.__about__ import (
        __version__,  # noqa: PLC0415 (deferred with the SDK)
    )

    sentry_sdk.init(
        dsn=dsn,
        traces_sample_rate=traces_sample_rate,
        integrations=[HttpxIntegration()],
        environment=environment,
        release=__version__,
        send_default_pii=False,
    )
    _sentry_enabled = True


def sentry_enabled() -> bool:
    """True once :func:`setup_sentry` has initialized the SDK this process."""
    return _sentry_enabled


def invocation_transaction(command: str | None) -> Any:
    """Return a transaction context manager named by ``command``.

    Returns ``None`` when Sentry is disabled so the caller skips wrapping the
    invocation entirely (no SDK import, no span machinery).
    """
    if not _sentry_enabled:
        return None

    import sentry_sdk  # noqa: PLC0415 (deferred so the import cost is paid only when enabled)

    return sentry_sdk.start_transaction(op="cli", name=command or "web-search-tool")


@contextmanager
def span(op: str, name: str | None = None, **data: Any) -> Iterator[Any]:
    """Open a child span carrying ``data``; a no-op when Sentry is disabled.

    Callers should pass only non-secret data, but as defense-in-depth every
    string value is run through the same redaction used for logs before it is
    attached — so a configured API key value can never reach a span, tag, or
    Sentry event even if passed by mistake. ``None`` data values are dropped.
    """
    if not _sentry_enabled:
        yield None
        return

    import sentry_sdk  # noqa: PLC0415 (deferred so the import cost is paid only when enabled)

    secrets = _current_secrets()
    with sentry_sdk.start_span(op=op, name=name) as current:
        for key, value in data.items():
            if value is None:
                continue
            current.set_data(
                key, _redact(value, secrets) if isinstance(value, str) else value
            )
        yield current


def capture_exception(error: BaseException) -> str | None:
    """Send ``error`` to Sentry as an event; return its id, or None when disabled."""
    if not _sentry_enabled:
        return None

    import sentry_sdk  # noqa: PLC0415 (deferred so the import cost is paid only when enabled)

    return sentry_sdk.capture_exception(error)


def flush(timeout: float = 5.0) -> None:
    """Block up to ``timeout`` seconds while queued events are sent; no-op when off.

    A short-lived CLI exits before Sentry's background transport would normally
    flush, so callers that need delivery (e.g. the diagnostic command) call this.
    """
    if not _sentry_enabled:
        return

    import sentry_sdk  # noqa: PLC0415 (deferred so the import cost is paid only when enabled)

    sentry_sdk.flush(timeout=timeout)
