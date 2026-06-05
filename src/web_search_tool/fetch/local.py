"""Tier 1 converter: fetch HTML locally and convert to markdown (no API key).

Uses the shared browser-UA httpx client and markdownify. Network/timeout errors
and hard HTTP statuses become ok=False attempts so the cascade can fall through.
"""

from __future__ import annotations

import httpx
from markdownify import markdownify as html_to_markdown

from web_search_tool.core.http import build_client
from web_search_tool.core.models import FetchAttempt
from web_search_tool.fetch.base import make_attempt

FETCHER_NAME = "markdownify"


class MarkdownifyFetcher:
    name = FETCHER_NAME

    def fetch(self, url: str, *, min_chars: int, timeout: float) -> FetchAttempt:
        try:
            with build_client(timeout=timeout) as client:
                response = client.get(url)
        except httpx.TimeoutException:
            return FetchAttempt(fetcher=self.name, ok=False, failure_reason="timeout")
        except httpx.HTTPError:
            return FetchAttempt(fetcher=self.name, ok=False, failure_reason="network")

        if response.status_code >= 400:
            return make_attempt(
                self.name, None, response.status_code, min_chars=min_chars
            )

        markdown = str(html_to_markdown(response.text)).strip()
        return make_attempt(
            self.name, markdown, response.status_code, min_chars=min_chars
        )
