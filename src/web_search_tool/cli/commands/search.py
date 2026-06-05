"""Search commands: generic multi-provider ``search`` plus the SerpAPI verticals.

Each command is a thin wrapper that builds a :class:`SearchRequest` for its
vertical and dispatches through the :class:`SearchEngine`; routing, SKIP
hard-fail, and normalization all live behind the engine and capability map.
"""

from __future__ import annotations

from typing import Annotated

import typer

from web_search_tool.cli.context import GlobalOptions, build_settings
from web_search_tool.cli.output import OutputFormat, resolve_format
from web_search_tool.core.models import (
    Envelope,
    ScholarSort,
    SearchRequest,
    Vertical,
)
from web_search_tool.search.engine import build_engine
from web_search_tool.sink.render import emit

LimitOpt = Annotated[int, typer.Option("--limit", "-n", help="Maximum results")]
FormatOpt = Annotated[
    OutputFormat | None,
    typer.Option("--format", "-f", help="Output format: table|json"),
]
CompactOpt = Annotated[
    bool, typer.Option("--compact", help="Compact JSON output (no indentation)")
]


def _dispatch(
    ctx: typer.Context,
    vertical: Vertical,
    query: str,
    *,
    limit: int,
    location: str | None = None,
    provider: str | None = None,
    min_cites: int | None = None,
    author: str | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    sort: ScholarSort | None = None,
    fmt: OutputFormat | None = None,
    compact: bool = False,
) -> None:
    opts: GlobalOptions = ctx.obj
    settings = build_settings(opts)
    engine = build_engine(settings)

    req = SearchRequest(
        vertical=vertical,
        query=query,
        limit=limit,
        location=location,
        provider=provider or opts.provider,
        min_cites=min_cites,
        author=author,
        year_from=year_from,
        year_to=year_to,
        sort=sort,
    )
    response = engine.run(req)

    envelope = Envelope(command=vertical.value, ok=True, data=response)
    chosen = (fmt.value if fmt else None) or opts.format
    emit(envelope, resolve_format(chosen), compact=compact or opts.compact)


def search_command(
    ctx: typer.Context,
    query: Annotated[str, typer.Argument(help="Search query")],
    provider: Annotated[
        str | None,
        typer.Option(
            "--provider", help="tavily|firecrawl|serpapi (default from config)"
        ),
    ] = None,
    limit: LimitOpt = 10,
    format: FormatOpt = None,
    compact: CompactOpt = False,
) -> None:
    """Generic web search via the selected provider (Tavily/Firecrawl/SerpAPI)."""
    _dispatch(
        ctx,
        Vertical.SEARCH,
        query,
        limit=limit,
        provider=provider,
        fmt=format,
        compact=compact,
    )


def news_command(
    ctx: typer.Context,
    query: Annotated[str, typer.Argument(help="News query")],
    limit: LimitOpt = 10,
    format: FormatOpt = None,
    compact: CompactOpt = False,
) -> None:
    """Google News results (source, date, thumbnail) via SerpAPI."""
    _dispatch(ctx, Vertical.NEWS, query, limit=limit, fmt=format, compact=compact)


def scholar_command(
    ctx: typer.Context,
    query: Annotated[str, typer.Argument(help="Scholarly query")],
    author: Annotated[
        str | None,
        typer.Option("--author", "-a", help="Filter by author (Scholar author: op)"),
    ] = None,
    min_cites: Annotated[
        int | None,
        typer.Option("--min-cites", help="Keep only results cited at least N times"),
    ] = None,
    since: Annotated[
        int | None, typer.Option("--since", help="Earliest publication year")
    ] = None,
    until: Annotated[
        int | None, typer.Option("--until", help="Latest publication year")
    ] = None,
    sort: Annotated[
        ScholarSort | None,
        typer.Option("--sort", help="relevance (default) | date | cites"),
    ] = None,
    limit: LimitOpt = 10,
    format: FormatOpt = None,
    compact: CompactOpt = False,
) -> None:
    """Google Scholar results (authors, year, citations, PDF) with filters."""
    _dispatch(
        ctx,
        Vertical.SCHOLAR,
        query,
        limit=limit,
        author=author,
        min_cites=min_cites,
        year_from=since,
        year_to=until,
        sort=sort,
        fmt=format,
        compact=compact,
    )


def jobs_command(
    ctx: typer.Context,
    query: Annotated[str, typer.Argument(help="Job query")],
    location: Annotated[
        str | None,
        typer.Option("--location", "-l", help="Geographic location (not 'remote')"),
    ] = None,
    limit: LimitOpt = 10,
    format: FormatOpt = None,
    compact: CompactOpt = False,
) -> None:
    """Google Jobs results (company, location, via) via SerpAPI."""
    _dispatch(
        ctx,
        Vertical.JOBS,
        query,
        limit=limit,
        location=location,
        fmt=format,
        compact=compact,
    )


def images_command(
    ctx: typer.Context,
    query: Annotated[str, typer.Argument(help="Image query")],
    limit: LimitOpt = 10,
    format: FormatOpt = None,
    compact: CompactOpt = False,
) -> None:
    """Google Images results (thumbnail, original, source) via SerpAPI."""
    _dispatch(ctx, Vertical.IMAGES, query, limit=limit, fmt=format, compact=compact)


def videos_command(
    ctx: typer.Context,
    query: Annotated[str, typer.Argument(help="Video query")],
    limit: LimitOpt = 10,
    format: FormatOpt = None,
    compact: CompactOpt = False,
) -> None:
    """Google Videos results (channel, duration) via SerpAPI."""
    _dispatch(ctx, Vertical.VIDEOS, query, limit=limit, fmt=format, compact=compact)


def reverse_image_command(
    ctx: typer.Context,
    image_url: Annotated[str, typer.Argument(help="URL of the image to look up")],
    limit: LimitOpt = 10,
    format: FormatOpt = None,
    compact: CompactOpt = False,
) -> None:
    """Google reverse-image matches for an image URL via SerpAPI."""
    _dispatch(
        ctx, Vertical.REVERSE_IMAGE, image_url, limit=limit, fmt=format, compact=compact
    )
