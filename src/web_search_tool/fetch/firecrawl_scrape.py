"""Tier 3 converter: Firecrawl scrape → markdown.

Firecrawl signals sites it cannot render; that is encoded as an ``unsupported``
soft failure (not raised). A missing/SKIP key or any other SDK error is likewise
an ok=False attempt so the cascade can finish and escalate.
"""

from __future__ import annotations

from web_search_tool.core.config import SKIP
from web_search_tool.core.models import FetchAttempt
from web_search_tool.fetch.base import make_attempt

FETCHER_NAME = "firecrawl"

# Substrings in a Firecrawl error that mean "this site cannot be scraped".
_UNSUPPORTED_HINTS = ("not supported", "unsupported", "no longer supported")


class FirecrawlScrapeFetcher:
    name = FETCHER_NAME

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key

    def fetch(self, url: str, *, min_chars: int, timeout: float) -> FetchAttempt:
        if not self._api_key or self._api_key == SKIP:
            return FetchAttempt(fetcher=self.name, ok=False, failure_reason="no_key")
        try:
            from firecrawl import (
                Firecrawl,  # noqa: PLC0415 (deferred; SDK optional for unit tests)
            )

            client = Firecrawl(api_key=self._api_key)
            scraped = client.scrape(url, formats=["markdown"])
            markdown = getattr(scraped, "markdown", None) or _dict_markdown(scraped)
        except Exception as e:  # noqa: BLE001 (soft failure: encode, do not raise)
            if _looks_unsupported(e):
                return make_attempt(self.name, None, 200, unsupported=True)
            return FetchAttempt(
                fetcher=self.name, ok=False, failure_reason="scrape_failed"
            )
        return make_attempt(self.name, markdown, 200, min_chars=min_chars)


def _dict_markdown(scraped: object) -> str | None:
    return scraped.get("markdown") if isinstance(scraped, dict) else None


def _looks_unsupported(error: Exception) -> bool:
    text = str(error).lower()
    return any(hint in text for hint in _UNSUPPORTED_HINTS)
