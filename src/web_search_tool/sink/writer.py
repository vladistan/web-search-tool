"""Content sink for fetch/compare: paging+cap, then stdout streaming or slug file.

Discovery output (search/verticals) stays in :mod:`sink.render`; this module owns
the content surface. Byte-offset paging and the ``--max-bytes`` cap are applied
via :func:`~web_search_tool.core.chunking.chunk` before anything is written, so
output stays bounded; results then stream to stdout or to a slug-named file.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from web_search_tool.core.chunking import chunk
from web_search_tool.sink.slug import build_slug_path

if TYPE_CHECKING:
    from web_search_tool.core.models import (
        CompareResult,
        Envelope,
        FetchResult,
        ResearchTask,
    )


@dataclass
class OutputOptions:
    format: str | None = None  # "json" | "markdown" | None (auto)
    compact: bool = False
    stdout: bool = False
    out_dir: Path | None = None
    offset: int = 0
    max_bytes: int | None = None


def _json(envelope: Envelope, *, compact: bool) -> str:
    payload = envelope.model_dump(mode="json")
    if compact:
        return json.dumps(payload, separators=(",", ":"))
    return json.dumps(payload, indent=2)


def _apply_paging(envelope: Envelope, result: FetchResult, opts: OutputOptions) -> None:
    if result.content is None:
        return
    chunked = chunk(result.content, offset=opts.offset, max_bytes=opts.max_bytes)
    result.content = chunked.content
    result.truncated = chunked.truncated
    result.next_offset = chunked.next_offset
    result.has_more = chunked.has_more
    envelope.truncated = chunked.truncated
    envelope.next_offset = chunked.next_offset
    envelope.has_more = chunked.has_more


def emit_fetch(envelope: Envelope, opts: OutputOptions) -> Path | None:
    """Emit a single :class:`FetchResult`. Returns the file path if one was written."""
    result: FetchResult = envelope.data
    _apply_paging(envelope, result, opts)

    if opts.format == "json":
        sys.stdout.write(_json(envelope, compact=opts.compact) + "\n")
        return None

    content = result.content or ""
    if opts.stdout:
        sys.stdout.write(content + "\n")
        return None

    out_dir = opts.out_dir or Path.cwd()
    out_dir.mkdir(parents=True, exist_ok=True)
    path = build_slug_path(result.url, now=datetime.now(), out_dir=out_dir)  # noqa: DTZ005
    path.write_text(content, encoding="utf-8")
    sys.stdout.write(f"{path}\n")
    return path


def emit_compare(envelope: Envelope, opts: OutputOptions) -> None:
    """Emit a :class:`CompareResult` as JSON or labeled side-by-side markdown."""
    if opts.format == "json":
        sys.stdout.write(_json(envelope, compact=opts.compact) + "\n")
        return
    compare: CompareResult = envelope.data
    blocks = [f"# Converter comparison for {compare.url}\n"]
    for attempt in compare.attempts:
        status = "ok" if attempt.ok else f"failed ({attempt.failure_reason})"
        body = attempt.text if attempt.ok else "(no content)"
        blocks.append(f"## {attempt.fetcher} — {status}\n\n{body}\n")
    sys.stdout.write("\n".join(blocks) + "\n")


def emit_resolve(
    envelope: Envelope, opts: OutputOptions, *, slug_token: str
) -> Path | None:
    """Emit a batch of :class:`FetchResult` (the ``resolve`` payload).

    JSON renders the whole envelope; markdown concatenates per-URL sections
    (content, or the escalation note for an exhausted URL) and either streams to
    stdout or writes one combined slug file. The cap/offset apply per URL.
    """
    results: list[FetchResult] = envelope.data
    for result in results:
        if result.content is not None:
            chunked = chunk(
                result.content, offset=opts.offset, max_bytes=opts.max_bytes
            )
            result.content = chunked.content
            result.truncated = chunked.truncated
            result.next_offset = chunked.next_offset
            result.has_more = chunked.has_more

    if opts.format == "json":
        sys.stdout.write(_json(envelope, compact=opts.compact) + "\n")
        return None

    blocks = []
    for result in results:
        if result.ok:
            body = result.content or ""
        elif result.escalation is not None:
            body = result.escalation.message
        else:
            body = "(fetch failed)"
        blocks.append(f"# {result.url}\n\n{body}\n")
    combined = "\n".join(blocks)

    if opts.stdout:
        sys.stdout.write(combined + "\n")
        return None

    out_dir = opts.out_dir or Path.cwd()
    out_dir.mkdir(parents=True, exist_ok=True)
    path = build_slug_path(slug_token, now=datetime.now(), out_dir=out_dir)  # noqa: DTZ005
    path.write_text(combined, encoding="utf-8")
    sys.stdout.write(f"{path}\n")
    return path


def emit_research(envelope: Envelope, opts: OutputOptions) -> None:
    """Emit a :class:`ResearchTask` as JSON, or the cited markdown report.

    Before completion (no content yet) prints a ``<request_id>: <status>`` line so
    the caller can poll later with ``research status``.
    """
    if opts.format == "json":
        sys.stdout.write(_json(envelope, compact=opts.compact) + "\n")
        return
    task: ResearchTask = envelope.data
    if not task.content:
        sys.stdout.write(f"{task.request_id}: {task.status}\n")
        return
    lines = [task.content, ""]
    if task.sources:
        lines.append("## Sources\n")
        lines += [f"{s.n}. {s.title or s.url} — {s.url}" for s in task.sources]
    sys.stdout.write("\n".join(lines) + "\n")
