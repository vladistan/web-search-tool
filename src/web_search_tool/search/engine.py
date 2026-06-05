"""SearchEngine — route a request via the capability map, normalize, enforce empty.

Generic ``search`` resolves its provider from ``--provider``/config among
:data:`SEARCH_PROVIDERS`; verticals resolve to a single provider+engine via
:data:`CAPABILITY_MAP`. SKIP conflicts hard-fail before any network call, and an
empty result set raises :class:`EmptyResultError` for a deterministic exit code.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from web_search_tool.core.capabilities import (
    CAPABILITY_MAP,
    SEARCH_PROVIDERS,
    ProviderSpec,
    validate_skips,
)
from web_search_tool.core.errors import EmptyResultError, UsageError
from web_search_tool.core.models import SearchRequest, SearchResponse, Vertical
from web_search_tool.providers.base import ProviderRegistry
from web_search_tool.providers.firecrawl import FirecrawlSearchProvider
from web_search_tool.providers.serpapi import SerpApiSearchProvider
from web_search_tool.providers.tavily import TavilySearchProvider

if TYPE_CHECKING:
    from web_search_tool.core.config import WebSearchSettings


class SearchEngine:
    def __init__(self, registry: ProviderRegistry, settings: WebSearchSettings) -> None:
        self._registry = registry
        self._settings = settings

    def run(self, req: SearchRequest) -> SearchResponse:
        validate_skips(self._settings, req.vertical)
        provider_name, spec = self._resolve(req)
        # Raises ConfigError/CredentialError on a SKIP'd or missing key.
        self._settings.require_provider_key(provider_name)
        provider = self._registry.get(provider_name)
        response = provider.search(req, spec)
        # Enforce --limit uniformly: SerpAPI verticals (news/scholar/jobs/...)
        # ignore the `num` hint and return ~100 rows, so cap client-side.
        response.results = response.results[: req.limit]
        if not response.results:
            msg = f"No results for {req.query!r}"
            raise EmptyResultError(msg)
        return response

    def _resolve(self, req: SearchRequest) -> tuple[str, ProviderSpec]:
        if req.vertical is Vertical.SEARCH:
            provider_name = req.provider or self._settings.default_provider
            if provider_name not in SEARCH_PROVIDERS:
                allowed = ", ".join(sorted(SEARCH_PROVIDERS))
                msg = (
                    f"Provider {provider_name!r} is not available for search "
                    f"(choose from: {allowed})."
                )
                raise UsageError(msg)
            # SerpAPI serves generic search via its plain "google" engine; the
            # other providers have no engine concept. results_key is unused for
            # generic search (each adapter knows its own container), hence "".
            engine = "google" if provider_name == "serpapi" else None
            return provider_name, ProviderSpec(provider_name, engine, "", False)
        spec = CAPABILITY_MAP[req.vertical]
        return spec.provider, spec


def build_engine(settings: WebSearchSettings) -> SearchEngine:
    """Wire a SearchEngine with all provider adapters keyed from ``settings``.

    Providers are registered unconditionally; a SKIP'd or missing key is gated by
    ``require_provider_key`` in :meth:`SearchEngine.run` before the key is used.
    """
    registry = ProviderRegistry()
    registry.register(TavilySearchProvider(settings.provider_key("tavily")))
    registry.register(FirecrawlSearchProvider(settings.provider_key("firecrawl")))
    registry.register(SerpApiSearchProvider(settings.provider_key("serpapi")))
    return SearchEngine(registry, settings)
