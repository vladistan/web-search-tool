"""Converter contract: the soft-failable ``(text, ok, failure_reason)`` rule.

Every converter returns a :class:`~web_search_tool.core.models.FetchAttempt`
rather than raising for an unusable result. :func:`classify` is the pure decision
that the cascade and tests pin down: a result fails when the site is unsupported,
the HTTP status is a hard error, or the extracted text is too short.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from web_search_tool.core.models import FetchAttempt

# Minimum usable extraction length; below this a converter is treated as failed.
MIN_CHARS = 200

# HTTP statuses that mean "this converter cannot serve the URL" (hard failures).
# 5xx is treated as hard via the >= 500 check in classify().
_HARD_HTTP_STATUSES = frozenset({401, 403, 404, 410})


class WebsiteNotSupportedError(Exception):
    """A converter (e.g. Firecrawl) reports it cannot handle this site."""


@runtime_checkable
class ContentFetcher(Protocol):
    name: str

    def fetch(self, url: str, *, min_chars: int, timeout: float) -> FetchAttempt:
        """Convert one URL to markdown; encode soft failures as ok=False.

        Never raises for short content, hard HTTP errors, or unsupported sites —
        those become ``ok=False`` attempts. Raises only on programmer/config error.
        """
        ...


def _is_hard_http(status: int | None) -> bool:
    return status is not None and (status in _HARD_HTTP_STATUSES or status >= 500)


def classify(
    text: str | None,
    status: int | None,
    *,
    min_chars: int = MIN_CHARS,
    unsupported: bool = False,
) -> tuple[bool, str | None]:
    """Return ``(ok, failure_reason)`` for a converter result.

    Failure precedence: unsupported site, then hard HTTP error, then too-short
    content. ``failure_reason`` is None only when the attempt succeeds.
    """
    if unsupported:
        return False, "unsupported"
    if _is_hard_http(status):
        return False, f"http_{status}"
    if not text or len(text) < min_chars:
        return False, "short_content"
    return True, None


def make_attempt(
    fetcher: str,
    text: str | None,
    status: int | None = 200,
    *,
    min_chars: int = MIN_CHARS,
    unsupported: bool = False,
) -> FetchAttempt:
    """Build a :class:`FetchAttempt` by applying the :func:`classify` rule."""
    ok, reason = classify(text, status, min_chars=min_chars, unsupported=unsupported)
    return FetchAttempt(
        fetcher=fetcher,
        ok=ok,
        text=text if ok else None,
        failure_reason=reason,
    )
