"""The ``test`` sub-commands: self-checks that exercise the tool's plumbing.

``test sentry`` drives the monitoring path end to end — it builds a small tree of
spans and sub-spans under the invocation transaction and sends one synthetic
(harmless) exception — so an operator can confirm their Sentry DSN, tracing, and
event delivery actually work without running a real search.
"""

from __future__ import annotations

import json
import time
from typing import Annotated, Any

import typer

from web_search_tool.cli.context import GlobalOptions, build_settings
from web_search_tool.core.errors import ConfigError
from web_search_tool.core.models import Envelope
from web_search_tool.core.monitoring import (
    capture_exception,
    flush,
    get_logger,
    sentry_enabled,
    span,
)

test_app = typer.Typer(
    help="Diagnostics that exercise the tool's plumbing.", no_args_is_help=True
)

_CompactOpt = Annotated[bool, typer.Option("--compact", help="Compact JSON output")]


class _SyntheticSentryError(Exception):
    """Raised and immediately captured by ``test sentry`` — never a real failure."""


def _emit(envelope: Envelope, *, compact: bool) -> None:
    payload = envelope.model_dump(mode="json")
    text = (
        json.dumps(payload, separators=(",", ":"))
        if compact
        else json.dumps(payload, indent=2)
    )
    typer.echo(text)


def _exercise_spans() -> list[str]:
    """Build a parent span with two children (one nesting a grandchild)."""
    created = ["test.workload", "test.db.query", "test.http.call", "test.parse"]
    with span("test.workload", "synthetic", phase="parent"):
        with span("test.db.query", "select", rows=3):
            time.sleep(0.01)
        # parse nests under http.call (entered first) — a grandchild span.
        with (
            span("test.http.call", "GET", url="https://example.test/ping"),
            span("test.parse", "json", bytes=128),
        ):
            time.sleep(0.01)
    return created


@test_app.command("sentry")
def test_sentry(
    ctx: typer.Context,
    compact: _CompactOpt = False,
) -> None:
    """Exercise Sentry: emit a span tree and a synthetic exception, then flush."""
    opts: GlobalOptions = ctx.obj
    settings = build_settings(opts)
    log = get_logger("test.sentry")

    if not sentry_enabled():
        msg = (
            "Sentry is not configured, so there is nothing to test. Set a DSN via "
            "SENTRY_DSN, [monitoring].sentry_dsn in your config, or leave it unset "
            "to keep monitoring off."
        )
        raise ConfigError(msg)

    log.info("emitting synthetic span tree", environment=settings.sentry_environment)
    spans = _exercise_spans()

    # A deliberately raised-and-caught error so a sample event reaches Sentry.
    try:
        raise _SyntheticSentryError(
            "Synthetic exception from `web-search-tool test sentry` — safe to ignore."
        )
    except _SyntheticSentryError as exc:
        event_id = capture_exception(exc)

    log.info("flushing events to Sentry", event_id=event_id)
    flush()

    data: dict[str, Any] = {
        "enabled": True,
        "environment": settings.sentry_environment,
        "traces_sample_rate": settings.sentry_traces_sample_rate,
        "transaction": "test",
        "spans": spans,
        "exception_event_id": event_id,
        "flushed": True,
    }
    _emit(Envelope(command="test", ok=True, data=data), compact=opts.compact or compact)
