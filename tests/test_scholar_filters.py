"""Scholar metadata (year) and filters: author op, year range, min-cites."""

from web_search_tool.core.capabilities import ProviderSpec
from web_search_tool.core.models import ScholarSort, SearchRequest, Vertical
from web_search_tool.providers import serpapi
from web_search_tool.providers.serpapi import _build_params, _extract_year


def _req(**kw):
    return SearchRequest(vertical=Vertical.SCHOLAR, query="rdf", limit=3, **kw)


def test_extract_year_from_summary():
    assert _extract_year("H Shi, Y Wang - ACM Computing, 2025 - dl.acm.org") == 2025
    assert _extract_year("no year here") is None
    assert _extract_year(None) is None


def test_scholar_normalizer_sets_year():
    raw = {
        "organic_results": [
            {
                "title": "T",
                "link": "http://x",
                "publication_info": {"summary": "A Author - Venue, 2023 - site"},
            }
        ]
    }
    resp = serpapi.normalize_scholar(raw, "q")
    assert resp.results[0].year == 2023


def test_author_filter_uses_scholar_operator():
    params = _build_params("google_scholar", _req(author="Strang"))
    assert params["q"] == 'rdf author:"Strang"'


def test_year_range_maps_to_native_params():
    params = _build_params("google_scholar", _req(year_from=2020, year_to=2024))
    assert params["as_ylo"] == 2020
    assert params["as_yhi"] == 2024


def test_min_cites_widens_the_fetch_pool():
    params = _build_params("google_scholar", _req(min_cites=50))
    assert params["num"] == 20  # _SCHOLAR_FILTER_POOL, not the display limit of 3


def test_no_filters_uses_display_limit_for_num():
    params = _build_params("google_scholar", _req())
    assert params["num"] == 3


def test_min_cites_filters_low_citation_results(monkeypatch):
    raw = {
        "organic_results": [
            {
                "title": "Low",
                "link": "http://a",
                "inline_links": {"cited_by": {"total": 5}},
            },
            {
                "title": "High",
                "link": "http://b",
                "inline_links": {"cited_by": {"total": 150}},
            },
        ]
    }
    provider = serpapi.SerpApiSearchProvider("k")
    monkeypatch.setattr(provider, "_call", lambda engine, params: raw)
    spec = ProviderSpec("serpapi", "google_scholar", "organic_results", True)
    resp = provider.search(_req(min_cites=100), spec)
    assert [r.title for r in resp.results] == ["High"]


def test_sort_date_sets_native_scisbd():
    params = _build_params("google_scholar", _req(sort=ScholarSort.DATE))
    assert params["scisbd"] == 2


def test_sort_cites_widens_the_pool():
    params = _build_params("google_scholar", _req(sort=ScholarSort.CITES))
    assert params["num"] == 20


def test_sort_relevance_does_not_widen_or_set_scisbd():
    params = _build_params("google_scholar", _req(sort=ScholarSort.RELEVANCE))
    assert params["num"] == 3
    assert "scisbd" not in params


def test_sort_cites_orders_results_by_citations(monkeypatch):
    raw = {
        "organic_results": [
            {
                "title": "Mid",
                "link": "http://a",
                "inline_links": {"cited_by": {"total": 50}},
            },
            {
                "title": "Top",
                "link": "http://b",
                "inline_links": {"cited_by": {"total": 300}},
            },
            {
                "title": "Low",
                "link": "http://c",
                "inline_links": {"cited_by": {"total": 2}},
            },
        ]
    }
    provider = serpapi.SerpApiSearchProvider("k")
    monkeypatch.setattr(provider, "_call", lambda engine, params: raw)
    spec = ProviderSpec("serpapi", "google_scholar", "organic_results", True)
    resp = provider.search(_req(sort=ScholarSort.CITES), spec)
    assert [r.title for r in resp.results] == ["Top", "Mid", "Low"]
