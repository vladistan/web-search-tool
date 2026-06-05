"""Byte-offset paging and size-cap truncation — a pure, fully-covered function.

Paging and the cap are orthogonal: the offset chooses *which* bytes (a window
from ``offset`` to end), the cap bounds *how many* of those bytes a single
response carries. The window is sliced first; only if that window overflows the
cap is it truncated and the marker appended. All math is on UTF-8 bytes so paging
offsets are stable regardless of multibyte characters.
"""

from __future__ import annotations

from dataclasses import dataclass

TRUNCATION_MARKER = "*OUTPUT TRUNCATED PLS INCREASE THE CAP OR DO CHUNKED REQUEST*"


@dataclass(frozen=True)
class ChunkResult:
    content: str
    truncated: bool
    next_offset: int | None
    has_more: bool


def chunk(
    content: str, *, offset: int = 0, max_bytes: int | None = None
) -> ChunkResult:
    """Slice ``content`` to the ``offset`` byte window, then cap at ``max_bytes``.

    Returns the (possibly truncated) text plus paging metadata. ``next_offset`` and
    ``has_more`` are set only when the cap cut the window short; an exact
    :data:`TRUNCATION_MARKER` is appended in that case.
    """
    data = content.encode("utf-8")
    offset = max(offset, 0)
    window = data[offset:]

    if max_bytes is not None and len(window) > max_bytes:
        kept = window[:max_bytes].decode("utf-8", errors="ignore")
        return ChunkResult(
            content=f"{kept}\n{TRUNCATION_MARKER}",
            truncated=True,
            next_offset=offset + max_bytes,
            has_more=True,
        )

    return ChunkResult(
        content=window.decode("utf-8", errors="ignore"),
        truncated=False,
        next_offset=None,
        has_more=False,
    )
