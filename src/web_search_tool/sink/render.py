"""Render envelopes to stdout as JSON or a rich table (minimal Phase 1 sink).

Phase 3 replaces this with the full content sink (slug files, stdout streaming,
size caps, byte-offset paging). For now it covers the two surfaces the search
command needs: clean JSON for pipes/agents and a readable table at a TTY.
"""

from __future__ import annotations

import json
import sys

from rich.console import Console
from rich.table import Table

from web_search_tool.core.models import Envelope, SearchResponse


def render_json(envelope: Envelope, *, compact: bool = False) -> str:
    """Serialize an envelope to a JSON string."""
    payload = envelope.model_dump(mode="json")
    if compact:
        return json.dumps(payload, separators=(",", ":"))
    return json.dumps(payload, indent=2)


def _render_search_table(response: SearchResponse, console: Console) -> None:
    table = Table(
        title=f"{response.vertical} via {response.provider}: {response.query}"
    )
    table.add_column("#", justify="right", style="cyan", no_wrap=True)
    table.add_column("Title", style="bold")
    table.add_column("URL", style="blue")
    table.add_column("Snippet")
    for i, result in enumerate(response.results, start=1):
        table.add_row(str(i), result.title, result.url, result.snippet or "")
    console.print(table)


def emit(envelope: Envelope, fmt: str, *, compact: bool = False) -> None:
    """Write the envelope to stdout in the resolved format.

    ``table`` renders search results as a rich table; every other format (and
    any non-search payload) falls back to JSON so output is never lost.
    """
    if fmt == "table" and isinstance(envelope.data, SearchResponse):
        _render_search_table(envelope.data, Console())
        return
    sys.stdout.write(render_json(envelope, compact=compact) + "\n")
