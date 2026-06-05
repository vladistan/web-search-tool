"""The ``resolve`` command: search, then fetch the top-N result URLs in one shot.

A one-stop primitive for agent workflows. It runs a generic search, takes the
top-N URLs, and fetches each through the cascade in auto-resolve mode — a URL
that exhausts its chain records an escalation but never aborts the batch. The
exit code reflects whether *any* URL resolved.
"""

from __future__ import annotations

from pathlib import Path  # noqa: TC003 (Typer needs the runtime annotation)
from typing import Annotated

import typer

from web_search_tool.cli.context import GlobalOptions, build_settings
from web_search_tool.core.errors import FetchChainExhaustedError
from web_search_tool.core.models import Envelope, SearchRequest, Vertical
from web_search_tool.fetch.cascade import build_cascade
from web_search_tool.search.engine import build_engine
from web_search_tool.sink.writer import OutputOptions, emit_resolve


def resolve_command(
    ctx: typer.Context,
    query: Annotated[str, typer.Argument(help="Search query to resolve")],
    vertical: Annotated[
        Vertical,
        typer.Option("--vertical", help="Search surface to resolve over"),
    ] = Vertical.SEARCH,
    limit: Annotated[
        int, typer.Option("--limit", "--top-n", "-n", help="How many URLs to fetch")
    ] = 5,
    provider: Annotated[
        str | None,
        typer.Option("--provider", help="Search provider override (generic search)"),
    ] = None,
    stdout: Annotated[
        bool, typer.Option("--stdout", help="Stream to stdout instead of a file")
    ] = False,
    out_dir: Annotated[
        Path | None, typer.Option("--out-dir", help="Directory for the output file")
    ] = None,
    offset: Annotated[int, typer.Option("--offset", help="Byte offset per URL")] = 0,
    max_bytes: Annotated[
        int | None, typer.Option("--max-bytes", help="Cap output bytes per URL")
    ] = None,
    output_format: Annotated[
        str | None, typer.Option("--format", "-f", help="json | markdown (default)")
    ] = None,
    timeout: Annotated[
        float, typer.Option("--timeout", help="Per-converter timeout in seconds")
    ] = 20.0,
) -> None:
    """Search, then fetch the top-N result URLs through the cascade."""
    opts: GlobalOptions = ctx.obj
    settings = build_settings(opts)
    engine = build_engine(settings)
    cascade = build_cascade(settings)

    req = SearchRequest(
        vertical=vertical,
        query=query,
        limit=limit,
        provider=provider or opts.provider,
    )
    response = engine.run(req)
    urls = [r.url for r in response.results if r.url][:limit]

    results = cascade.run_batch(urls, timeout=timeout, surface_errors=False)

    any_ok = any(r.ok for r in results)
    envelope = Envelope(command="resolve", ok=any_ok, data=results)
    out_opts = OutputOptions(
        format=output_format,
        compact=opts.compact,
        stdout=stdout,
        out_dir=out_dir,
        offset=offset,
        max_bytes=max_bytes,
    )
    emit_resolve(envelope, out_opts, slug_token=query)

    if not any_ok:
        msg = (
            f"All {len(urls)} resolved URLs exhausted their fetch chains for {query!r}."
        )
        raise FetchChainExhaustedError(msg)
