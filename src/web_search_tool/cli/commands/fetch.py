"""The ``fetch`` command: a single URL through the converter cascade.

Default is a probe (surface errors): walk the chain, first success wins, total
failure raises chain-exhaustion with the escalation signal. ``--compare`` runs
every converter labeled side-by-side; ``--raw-html`` forces the local
markdownify-only path. Output is paged/capped then streamed or written to a file.
"""

from __future__ import annotations

from pathlib import Path  # noqa: TC003 (Typer needs the runtime annotation)
from typing import Annotated

import typer

from web_search_tool.cli.context import GlobalOptions, build_settings
from web_search_tool.core.errors import UsageError
from web_search_tool.core.models import Envelope
from web_search_tool.fetch.cascade import build_cascade
from web_search_tool.sink.writer import OutputOptions, emit_compare, emit_fetch

_LOCAL_FETCHER = "markdownify"


def fetch_command(
    ctx: typer.Context,
    url: Annotated[str, typer.Argument(help="URL to fetch and convert to markdown")],
    order: Annotated[
        str | None,
        typer.Option(
            "--order",
            "--chain",
            help="Comma-separated converter order (markdownify,tavily,firecrawl)",
        ),
    ] = None,
    raw_html: Annotated[
        bool,
        typer.Option("--raw-html", help="Local markdownify only (no API converters)"),
    ] = False,
    compare: Annotated[
        bool,
        typer.Option("--compare", "--all", help="Run all converters, labeled"),
    ] = False,
    stdout: Annotated[
        bool, typer.Option("--stdout", help="Stream to stdout instead of a file")
    ] = False,
    out_dir: Annotated[
        Path | None, typer.Option("--out-dir", help="Directory for the output file")
    ] = None,
    offset: Annotated[
        int, typer.Option("--offset", help="Byte offset to start the output window")
    ] = 0,
    max_bytes: Annotated[
        int | None, typer.Option("--max-bytes", help="Cap output bytes (truncates)")
    ] = None,
    output_format: Annotated[
        str | None, typer.Option("--format", "-f", help="json | markdown (default)")
    ] = None,
    timeout: Annotated[
        float, typer.Option("--timeout", help="Per-converter timeout in seconds")
    ] = 20.0,
) -> None:
    """Fetch a URL through the cascade and emit markdown (or compare converters)."""
    opts: GlobalOptions = ctx.obj
    settings = build_settings(opts)
    cascade = build_cascade(settings)

    out_opts = OutputOptions(
        format=output_format,
        compact=opts.compact,
        stdout=stdout,
        out_dir=out_dir,
        offset=offset,
        max_bytes=max_bytes,
    )

    if compare:
        result = cascade.run_compare(url, timeout=timeout)
        emit_compare(Envelope(command="fetch", ok=True, data=result), out_opts)
        return

    resolved_order = _resolve_order(order, raw_html=raw_html)
    results = cascade.run_batch(
        [url], order=resolved_order, timeout=timeout, surface_errors=True
    )
    emit_fetch(Envelope(command="fetch", ok=True, data=results[0]), out_opts)


def _resolve_order(order: str | None, *, raw_html: bool) -> list[str] | None:
    parsed = (
        [name.strip() for name in order.split(",") if name.strip()] if order else None
    )
    if raw_html:
        if parsed is not None and _LOCAL_FETCHER not in parsed:
            msg = f"--raw-html needs {_LOCAL_FETCHER!r} in the chain, got {parsed}."
            raise UsageError(msg)
        return [_LOCAL_FETCHER]
    return parsed
