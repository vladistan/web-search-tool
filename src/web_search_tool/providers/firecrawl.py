"""Firecrawl adapter. Firecrawl returns attribute-access objects with no score.

The SDK boundary flattens each result object to a plain dict so the normalizer
stays pure and fixture-testable; the normalizer maps those dicts to
:class:`SearchResult` with ``score=None`` (Firecrawl reports no relevance score).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from web_search_tool.core.errors import ProviderError
from web_search_tool.core.models import SearchResponse, SearchResult, Vertical
from web_search_tool.core.monitoring import span

if TYPE_CHECKING:
    from web_search_tool.core.capabilities import ProviderSpec
    from web_search_tool.core.models import SearchRequest

PROVIDER_NAME = "firecrawl"


def normalize_firecrawl(rows: list[dict[str, Any]], query: str) -> SearchResponse:
    """Flattened Firecrawl web results → :class:`SearchResult` (score=None)."""
    results: list[SearchResult] = [
        SearchResult(
            title=str(row.get("title", "")),
            url=str(row.get("url", "")),
            snippet=str(row.get("description")) if row.get("description") else None,
            score=None,
        )
        for row in rows
    ]
    return SearchResponse(
        vertical=Vertical.SEARCH, provider=PROVIDER_NAME, query=query, results=results
    )


def _field(obj: Any, key: str) -> Any:
    """Read ``key`` whether the SDK result is a dict or an attribute object."""
    if isinstance(obj, dict):
        return obj.get(key)
    return getattr(obj, key, None)


class FirecrawlSearchProvider:
    name = PROVIDER_NAME

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key

    def search(self, req: SearchRequest, spec: ProviderSpec) -> SearchResponse:
        try:
            from firecrawl import (
                Firecrawl,  # noqa: PLC0415 (deferred; SDK optional for unit tests)
            )
        except ImportError as e:  # pragma: no cover - exercised only without the SDK
            msg = "The 'firecrawl-py' package is required for Firecrawl search."
            raise ProviderError(msg) from e
        try:
            with span("provider.search", PROVIDER_NAME, provider=PROVIDER_NAME) as s:
                client = Firecrawl(api_key=self._api_key)
                response = client.search(req.query, limit=req.limit)
                web = _field(response, "web") or []
                rows = [
                    {
                        "title": _field(item, "title"),
                        "description": _field(item, "description"),
                        "url": _field(item, "url"),
                    }
                    for item in web
                ]
                if s is not None:
                    s.set_data("n_results", len(rows))
        except Exception as e:  # noqa: BLE001 (SDK raises a variety of error types)
            msg = f"Firecrawl request failed: {e}"
            raise ProviderError(msg) from e
        return normalize_firecrawl(rows, req.query)
