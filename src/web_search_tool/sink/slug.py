"""Collision-safe, filesystem-safe slug paths for content files.

A slug is ``<timestamp>-<sanitized token>`` so files sort chronologically and
carry a hint of their source. The clock and existence check are injected so the
builder is deterministic under test; on conflict a numeric suffix is appended.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable
    from datetime import datetime

_SLUG_MAX_LEN = 40
_NON_SLUG = re.compile(r"[^a-z0-9]+")


def slugify_token(token: str, *, max_len: int = _SLUG_MAX_LEN) -> str:
    """Lowercase, collapse non-alphanumerics to single dashes, bound the length."""
    slug = _NON_SLUG.sub("-", token.lower()).strip("-")
    slug = slug[:max_len].strip("-")
    return slug or "untitled"


def build_slug_path(
    token: str,
    *,
    now: datetime,
    out_dir: Path,
    suffix: str = ".md",
    exists: Callable[[Path], bool] = Path.exists,
) -> Path:
    """Return a unique ``out_dir/<ts>-<token>.md`` path, suffixing on conflict."""
    base = f"{now:%Y%m%dT%H%M%S}-{slugify_token(token)}"
    candidate = out_dir / f"{base}{suffix}"
    counter = 1
    while exists(candidate):
        candidate = out_dir / f"{base}-{counter}{suffix}"
        counter += 1
    return candidate
