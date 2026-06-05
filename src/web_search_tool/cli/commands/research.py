"""The ``research`` sub-commands: launch and poll Tavily deep research.

``research run`` launches a task and (without ``--wait``) returns its request_id
immediately; ``research status <id>`` looks it up once. ``--wait`` polls until a
terminal status or the bounded max-wait, on which it emits the current state and
exits with the TIMEOUT code so the caller can resume later via ``research status``.
"""

from __future__ import annotations

import time
from pathlib import Path  # noqa: TC003 (Typer needs the runtime annotation)
from typing import TYPE_CHECKING, Annotated

import typer

from web_search_tool.cli.context import GlobalOptions, build_settings
from web_search_tool.core.errors import TimeoutError
from web_search_tool.core.models import Envelope
from web_search_tool.providers.tavily import (
    TavilyResearchClient,
    build_file_attachments,
)
from web_search_tool.sink.writer import OutputOptions, emit_research

if TYPE_CHECKING:
    from collections.abc import Callable

    from web_search_tool.core.models import ResearchTask

research_app = typer.Typer(help="Deep cited research via Tavily.", no_args_is_help=True)

# Statuses at which polling stops; everything else is still in progress.
_TERMINAL_STATUSES = frozenset({"completed", "failed", "error"})

_FormatOpt = Annotated[
    str | None, typer.Option("--format", "-f", help="json | markdown (default)")
]
_StdoutOpt = Annotated[bool, typer.Option("--stdout", help="Stream to stdout")]


def poll_until_terminal(
    fetch: Callable[[str], ResearchTask],
    request_id: str,
    *,
    interval: float,
    max_wait: float,
    sleep: Callable[[float], None] = time.sleep,
    monotonic: Callable[[], float] = time.monotonic,
) -> tuple[ResearchTask, bool]:
    """Poll ``fetch`` until a terminal status or ``max_wait``.

    Returns ``(task, timed_out)``; ``timed_out`` is True only when the deadline
    passed before a terminal status. ``sleep``/``monotonic`` are injected for tests.
    """
    deadline = monotonic() + max_wait
    while True:
        task = fetch(request_id)
        if task.status in _TERMINAL_STATUSES:
            return task, False
        if monotonic() >= deadline:
            return task, True
        sleep(interval)


def _research_client(ctx: typer.Context) -> tuple[TavilyResearchClient, GlobalOptions]:
    opts: GlobalOptions = ctx.obj
    settings = build_settings(opts)
    key = settings.require_provider_key("tavily")  # raises on SKIP/missing
    return TavilyResearchClient(key), opts


@research_app.command("run")
def research_run(
    ctx: typer.Context,
    query: Annotated[str, typer.Argument(help="Research question")],
    model: Annotated[str, typer.Option("--model", help="mini | pro | auto")] = "mini",
    file: Annotated[
        list[Path] | None,
        typer.Option(
            "--file",
            help="Attach a local .txt/.md/.json file as context (repeatable, max 5)",
            exists=True,
            dir_okay=False,
            readable=True,
        ),
    ] = None,
    wait: Annotated[
        bool, typer.Option("--wait", help="Poll until the report is ready")
    ] = False,
    interval: Annotated[
        float, typer.Option("--interval", help="Poll interval seconds")
    ] = 5.0,
    max_wait: Annotated[
        float, typer.Option("--max-wait", help="Max seconds to wait")
    ] = 300.0,
    output_format: _FormatOpt = None,
    stdout: _StdoutOpt = False,
) -> None:
    """Launch a deep-research task; with --wait, poll until ready or timeout."""
    client, opts = _research_client(ctx)
    out_opts = OutputOptions(format=output_format, compact=opts.compact, stdout=stdout)

    attachments = build_file_attachments(file) if file else None
    task = client.launch(query, model=model, files=attachments)
    if not wait:
        emit_research(Envelope(command="research", ok=True, data=task), out_opts)
        return

    final, timed_out = poll_until_terminal(
        client.status, task.request_id, interval=interval, max_wait=max_wait
    )
    final.model = final.model or model
    emit_research(Envelope(command="research", ok=not timed_out, data=final), out_opts)
    if timed_out:
        msg = (
            f"Research {final.request_id} did not complete within "
            f"{int(max_wait)}s (status={final.status}); resume with: "
            f"research status {final.request_id}"
        )
        raise TimeoutError(msg)


@research_app.command("status")
def research_status(
    ctx: typer.Context,
    request_id: Annotated[str, typer.Argument(help="Research task request_id")],
    output_format: _FormatOpt = None,
    stdout: _StdoutOpt = False,
) -> None:
    """Look up a research task once and emit its status (or completed report)."""
    client, opts = _research_client(ctx)
    task = client.status(request_id)
    out_opts = OutputOptions(format=output_format, compact=opts.compact, stdout=stdout)
    emit_research(Envelope(command="research", ok=True, data=task), out_opts)
