"""CascadeEngine — ordering and error semantics over the converter tiers.

``run_one`` walks the order and returns the first ok attempt; ``run_compare``
runs every converter unconditionally; ``run_batch`` auto-resolves each URL and,
only when ``surface_errors`` is set (single-URL probe), re-raises chain
exhaustion as :class:`FetchChainExhaustedError` carrying the escalation signal.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from web_search_tool.core.errors import FetchChainExhaustedError, UsageError
from web_search_tool.core.models import (
    ESCALATION_MESSAGE,
    CompareResult,
    EscalationSignal,
    FetchResult,
)
from web_search_tool.core.monitoring import span
from web_search_tool.fetch.base import MIN_CHARS
from web_search_tool.fetch.firecrawl_scrape import FirecrawlScrapeFetcher
from web_search_tool.fetch.local import MarkdownifyFetcher
from web_search_tool.fetch.tavily_extract import TavilyExtractFetcher

if TYPE_CHECKING:
    from web_search_tool.core.config import WebSearchSettings
    from web_search_tool.fetch.base import ContentFetcher

_DEFAULT_TIMEOUT = 20.0


class CascadeEngine:
    def __init__(self, fetchers: list[ContentFetcher]) -> None:
        self._by_name = {f.name: f for f in fetchers}
        self._default_order = [f.name for f in fetchers]

    def _resolve_order(self, order: list[str] | None) -> list[str]:
        if order is None:
            return self._default_order
        unknown = [name for name in order if name not in self._by_name]
        if unknown:
            known = ", ".join(self._default_order)
            msg = f"Unknown converter(s) {unknown}; available: {known}."
            raise UsageError(msg)
        return order

    def run_one(
        self,
        url: str,
        *,
        order: list[str] | None = None,
        min_chars: int = MIN_CHARS,
        timeout: float = _DEFAULT_TIMEOUT,
    ) -> FetchResult:
        attempts = []
        with span("fetch.cascade", url, url=url) as cascade_span:
            for name in self._resolve_order(order):
                with span("fetch.tier", name, tier=name, url=url) as tier_span:
                    attempt = self._by_name[name].fetch(
                        url, min_chars=min_chars, timeout=timeout
                    )
                    if tier_span is not None:
                        tier_span.set_data("status", attempt.failure_reason or "ok")
                        tier_span.set_data("n_chars", len(attempt.text or ""))
                attempts.append(attempt)
                if attempt.ok:
                    if cascade_span is not None:
                        cascade_span.set_data("winner", name)
                    return FetchResult(
                        url=url,
                        ok=True,
                        content=attempt.text,
                        winner=name,
                        attempts=attempts,
                    )
            if cascade_span is not None:
                cascade_span.set_data("winner", None)
        return FetchResult(
            url=url, ok=False, attempts=attempts, escalation=EscalationSignal(url=url)
        )

    def run_compare(
        self,
        url: str,
        *,
        min_chars: int = MIN_CHARS,
        timeout: float = _DEFAULT_TIMEOUT,
    ) -> CompareResult:
        attempts = []
        for name in self._default_order:
            with span("fetch.tier", name, tier=name, url=url) as tier_span:
                attempt = self._by_name[name].fetch(
                    url, min_chars=min_chars, timeout=timeout
                )
                if tier_span is not None:
                    tier_span.set_data("status", attempt.failure_reason or "ok")
                    tier_span.set_data("n_chars", len(attempt.text or ""))
            attempts.append(attempt)
        return CompareResult(url=url, attempts=attempts)

    def run_batch(
        self,
        urls: list[str],
        *,
        order: list[str] | None = None,
        min_chars: int = MIN_CHARS,
        timeout: float = _DEFAULT_TIMEOUT,
        surface_errors: bool = False,
    ) -> list[FetchResult]:
        results = []
        for url in urls:
            result = self.run_one(
                url, order=order, min_chars=min_chars, timeout=timeout
            )
            if not result.ok and surface_errors:
                msg = f"{ESCALATION_MESSAGE} ({url})"
                raise FetchChainExhaustedError(msg)
            results.append(result)
        return results


def build_cascade(settings: WebSearchSettings) -> CascadeEngine:
    """Wire the cascade in tier order: markdownify → tavily → firecrawl."""
    return CascadeEngine(
        [
            MarkdownifyFetcher(),
            TavilyExtractFetcher(settings.provider_key("tavily")),
            FirecrawlScrapeFetcher(settings.provider_key("firecrawl")),
        ]
    )
