"""Capability map routing and SKIP hard-fail — the branchy decision core."""

import pytest

from web_search_tool.core.capabilities import (
    CAPABILITY_MAP,
    SEARCH_PROVIDERS,
    resolve_vertical,
    validate_skips,
)
from web_search_tool.core.config import WebSearchSettings
from web_search_tool.core.errors import ConfigError
from web_search_tool.core.models import Vertical

_SERP_ONLY = [Vertical.JOBS, Vertical.SCHOLAR]
_SERP_OPTIONAL = [
    Vertical.NEWS,
    Vertical.IMAGES,
    Vertical.VIDEOS,
    Vertical.REVERSE_IMAGE,
]


def test_every_vertical_except_search_is_mapped():
    mapped = set(CAPABILITY_MAP)
    expected = set(Vertical) - {Vertical.SEARCH}
    assert mapped == expected


def test_search_providers_are_the_three_adapters():
    assert frozenset({"tavily", "firecrawl", "serpapi"}) == SEARCH_PROVIDERS


@pytest.mark.parametrize("vertical", list(CAPABILITY_MAP))
def test_each_vertical_resolves_to_one_serpapi_spec(vertical):
    spec = resolve_vertical(vertical)
    assert spec.provider == "serpapi"
    assert spec.engine and spec.engine.startswith("google")
    assert spec.results_key


def test_resolve_vertical_rejects_generic_search():
    with pytest.raises(ConfigError, match="single-provider"):
        resolve_vertical(Vertical.SEARCH)


@pytest.mark.parametrize("vertical", _SERP_ONLY)
def test_serp_only_vertical_hard_fails_when_skipped(vertical):
    settings = WebSearchSettings(serpapi_api_key="SKIP")
    with pytest.raises(ConfigError, match="SKIP"):
        validate_skips(settings, vertical)


@pytest.mark.parametrize("vertical", _SERP_OPTIONAL)
def test_optional_serp_vertical_tolerates_skip(vertical):
    # These verticals are not serp_only, so a SKIP does not hard-fail here.
    settings = WebSearchSettings(serpapi_api_key="SKIP")
    validate_skips(settings, vertical)


def test_generic_search_is_never_blocked_by_skip():
    settings = WebSearchSettings(serpapi_api_key="SKIP")
    validate_skips(settings, Vertical.SEARCH)


@pytest.mark.parametrize("vertical", _SERP_ONLY)
def test_serp_only_vertical_passes_with_real_key(vertical):
    settings = WebSearchSettings(serpapi_api_key="real-key")
    validate_skips(settings, vertical)
