"""Shared httpx client factory.

A single place to build HTTP clients so every component uses the same
browser-like User-Agent, timeout, and redirect policy. v1 is single-shot: no
automatic retries (deferred to a future phase).
"""

from __future__ import annotations

import httpx

# A browser-like UA reduces trivial bot blocks on the local fetch tier.
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36 web-search-tool"
)

DEFAULT_TIMEOUT = 20.0


def build_client(timeout: float = DEFAULT_TIMEOUT) -> httpx.Client:
    """Return an httpx.Client with the shared UA, timeout, and redirect policy."""
    return httpx.Client(
        headers={"User-Agent": USER_AGENT},
        timeout=httpx.Timeout(timeout),
        follow_redirects=True,
    )
