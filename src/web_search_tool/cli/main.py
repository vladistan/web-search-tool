"""web-search-tool entry point: Typer root, global options, error→exit mapping."""

from __future__ import annotations

from pathlib import Path  # noqa: TC003 (Typer needs the runtime annotation)
from typing import Annotated

import typer

from web_search_tool.__about__ import __version__
from web_search_tool.cli.commands.diagnostics import test_app
from web_search_tool.cli.commands.fetch import fetch_command
from web_search_tool.cli.commands.research import research_app
from web_search_tool.cli.commands.resolve import resolve_command
from web_search_tool.cli.commands.search import (
    images_command,
    jobs_command,
    news_command,
    reverse_image_command,
    scholar_command,
    search_command,
    videos_command,
)
from web_search_tool.cli.context import GlobalOptions, build_settings
from web_search_tool.cli.output import (
    OutputFormat,  # noqa: TC001 (Typer needs runtime type)
)
from web_search_tool.core.errors import WebSearchError
from web_search_tool.core.monitoring import (
    invocation_transaction,
    sanitize_error,
    setup_logging,
    setup_sentry,
)

app = typer.Typer(
    help="web-search-tool - unified search/fetch over Tavily, Firecrawl, and SerpAPI",
    invoke_without_command=True,
    no_args_is_help=False,
)

app.command("search")(search_command)
app.command("news")(news_command)
app.command("scholar")(scholar_command)
app.command("jobs")(jobs_command)
app.command("images")(images_command)
app.command("videos")(videos_command)
app.command("reverse-image")(reverse_image_command)
app.command("fetch")(fetch_command)
app.command("resolve")(resolve_command)
app.add_typer(research_app, name="research")
app.add_typer(test_app, name="test")


def version_callback(value: bool) -> None:
    """Eagerly print the version and exit before any command runs."""
    if value:
        typer.echo(f"web-search-tool {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    ctx: typer.Context,
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            "-V",
            help="Show version and exit",
            callback=version_callback,
            is_eager=True,
        ),
    ] = False,
    verbose: Annotated[
        bool,
        typer.Option("--verbose", help="Enable debug logging"),
    ] = False,
    provider: Annotated[
        str | None,
        typer.Option("--provider", help="Search provider (default from config)"),
    ] = None,
    format: Annotated[
        OutputFormat | None,
        typer.Option("--format", "-f", help="Output format: table|json"),
    ] = None,
    compact: Annotated[
        bool,
        typer.Option("--compact", help="Compact JSON output (no indentation)"),
    ] = False,
    config_file: Annotated[
        Path | None,
        typer.Option("--config", help="Path to config TOML file"),
    ] = None,
) -> None:
    """Configure logging/monitoring and stash global options on the context."""
    setup_logging(verbose)

    opts = GlobalOptions(
        verbose=verbose,
        provider=provider,
        format=format.value if format else None,
        compact=compact,
        config_file=config_file,
    )
    ctx.obj = opts

    # Resolve settings so Sentry config is sourced with the same precedence as
    # everything else (flag > env > config > default), then enable monitoring.
    settings = build_settings(opts)
    setup_sentry(
        settings.sentry_dsn,
        settings.sentry_environment,
        settings.sentry_traces_sample_rate,
    )

    # Wrap the whole invocation in one transaction named by command. with_resource
    # keeps it active until the Click context tears down (after the command runs).
    transaction = invocation_transaction(ctx.invoked_subcommand)
    if transaction is not None:
        ctx.with_resource(transaction)

    if ctx.invoked_subcommand is None:
        typer.echo(ctx.get_help())
        raise typer.Exit()


def run() -> None:
    """Process entry point: run the app and map errors to deterministic exit codes."""
    try:
        app()
    except WebSearchError as e:
        typer.echo(f"Error: {sanitize_error(e.message)}", err=True)
        raise SystemExit(e.exit_code) from None
    except SystemExit:
        raise
    except KeyboardInterrupt:
        raise SystemExit(130) from None
    except Exception as e:  # noqa: BLE001 (last-resort guard for the CLI boundary)
        typer.echo(f"Error: {sanitize_error(str(e))}", err=True)
        raise SystemExit(1) from None
