"""Provider Protocol and registry — the narrow seam every adapter conforms to.

Heterogeneous SDK shapes (Tavily dicts, Firecrawl objects, SerpAPI nested dicts)
are normalized behind :class:`SearchProvider` so they never leak inward. The
:class:`ProviderRegistry` holds the providers that are actually configured for
this invocation; requesting an absent one raises :class:`UsageError`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

from web_search_tool.core.errors import UsageError

if TYPE_CHECKING:
    from web_search_tool.core.capabilities import ProviderSpec
    from web_search_tool.core.models import SearchRequest, SearchResponse


# runtime_checkable so adapters can be isinstance-verified at registration time.
@runtime_checkable
class SearchProvider(Protocol):
    name: str

    def search(self, req: SearchRequest, spec: ProviderSpec) -> SearchResponse:
        """Execute the request and return normalized results.

        ``spec`` carries the SerpAPI engine/results_key for verticals; non-serp
        providers ignore it. Raises ProviderError on API failure.
        """
        ...


class ProviderRegistry:
    def __init__(self) -> None:
        self._providers: dict[str, SearchProvider] = {}

    def register(self, provider: SearchProvider) -> None:
        self._providers[provider.name] = provider

    def get(self, name: str) -> SearchProvider:
        provider = self._providers.get(name)
        if provider is None:
            available = ", ".join(sorted(self._providers)) or "none"
            msg = f"Provider {name!r} is not available (configured: {available})."
            raise UsageError(msg)
        return provider

    def names(self) -> frozenset[str]:
        return frozenset(self._providers)
