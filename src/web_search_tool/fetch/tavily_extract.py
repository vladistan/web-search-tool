"""Tier 2 converter: Tavily extract. Returns the page's raw_content as markdown.

A missing/SKIP key or any SDK error becomes an ok=False attempt so the cascade
falls through rather than aborting.
"""

from __future__ import annotations

from web_search_tool.core.config import SKIP
from web_search_tool.core.models import FetchAttempt
from web_search_tool.fetch.base import make_attempt

FETCHER_NAME = "tavily"


class TavilyExtractFetcher:
    name = FETCHER_NAME

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key

    def fetch(self, url: str, *, min_chars: int, timeout: float) -> FetchAttempt:
        if not self._api_key or self._api_key == SKIP:
            return FetchAttempt(fetcher=self.name, ok=False, failure_reason="no_key")
        try:
            from tavily import (
                TavilyClient,  # noqa: PLC0415 (deferred; SDK optional for unit tests)
            )

            client = TavilyClient(api_key=self._api_key)
            result = dict(client.extract([url]))
            rows = result.get("results", [])
            raw = rows[0].get("raw_content") if rows else None
        except Exception:  # noqa: BLE001 (soft failure: let the cascade fall through)
            return FetchAttempt(
                fetcher=self.name, ok=False, failure_reason="extract_failed"
            )
        return make_attempt(self.name, raw, 200, min_chars=min_chars)
