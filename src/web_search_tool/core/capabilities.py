"""Capability map — the single source of truth for routing and SKIP hard-fail.

Generic ``search`` is multi-provider: its provider is resolved at runtime from
``--provider``/config among :data:`SEARCH_PROVIDERS`. The single-provider
verticals each bind to exactly one provider+engine+results_key via
:data:`CAPABILITY_MAP`. ``serp_only`` verticals hard-fail when their provider is
opted out with ``SKIP`` because nothing else can serve them.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

from web_search_tool.core.errors import ConfigError
from web_search_tool.core.models import Vertical

if TYPE_CHECKING:
    from web_search_tool.core.config import WebSearchSettings


class ProviderSpec(NamedTuple):
    provider: str
    engine: str | None  # SerpAPI engine (e.g. "google_jobs"); None for non-serp
    results_key: str  # SDK results container (e.g. "jobs_results")
    serp_only: bool  # True → hard-fail if its provider is SKIP


# Generic search is multi-provider, resolved at runtime from --provider/config.
SEARCH_PROVIDERS: frozenset[str] = frozenset({"tavily", "firecrawl", "serpapi"})
SEARCH_DEFAULT_PROVIDER: str = "serpapi"

# Single-provider verticals. All are SerpAPI-backed in v1.
CAPABILITY_MAP: dict[Vertical, ProviderSpec] = {
    Vertical.NEWS: ProviderSpec("serpapi", "google_news", "news_results", False),
    Vertical.JOBS: ProviderSpec("serpapi", "google_jobs", "jobs_results", True),
    Vertical.SCHOLAR: ProviderSpec(
        "serpapi", "google_scholar", "organic_results", True
    ),
    Vertical.IMAGES: ProviderSpec("serpapi", "google_images", "images_results", False),
    Vertical.VIDEOS: ProviderSpec("serpapi", "google_videos", "video_results", False),
    Vertical.REVERSE_IMAGE: ProviderSpec(
        "serpapi", "google_reverse_image", "image_results", False
    ),
}


def resolve_vertical(vertical: Vertical) -> ProviderSpec:
    """Return the :class:`ProviderSpec` bound to a single-provider vertical.

    Raises :class:`ConfigError` for the generic ``SEARCH`` vertical, which is
    multi-provider and resolved separately from :data:`SEARCH_PROVIDERS`.
    """
    spec = CAPABILITY_MAP.get(vertical)
    if spec is None:
        msg = f"{vertical!r} is not a single-provider vertical"
        raise ConfigError(msg)
    return spec


def validate_skips(settings: WebSearchSettings, vertical: Vertical) -> None:
    """Hard-fail if the requested ``vertical`` needs a provider opted out via SKIP.

    Only serp-only verticals are checked; generic ``SEARCH`` (and any non-serp
    vertical) is a no-op because another provider can serve it.
    """
    spec = CAPABILITY_MAP.get(vertical)
    if spec is None or not spec.serp_only:
        return
    if settings.is_skipped(spec.provider):
        env_var = f"{spec.provider.upper()}_API_KEY"
        msg = (
            f"The {vertical.value!r} vertical requires the {spec.provider!r} "
            f"provider, but {env_var}=SKIP. Unset {env_var} or set a real key."
        )
        raise ConfigError(msg)
