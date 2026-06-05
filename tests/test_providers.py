"""Normalizer tests for every provider/vertical, driven by real golden fixtures."""

from web_search_tool.core.models import (
    JobResult,
    MediaResult,
    NewsResult,
    ScholarResult,
    SearchResult,
    Vertical,
)
from web_search_tool.providers import firecrawl, serpapi, tavily

# --- SerpAPI verticals (captured real responses) ---------------------------------


def test_news_normalizes_to_news_results(load_fixture):
    resp = serpapi.normalize_news(load_fixture("serpapi_news.json"), "rust")
    assert resp.vertical is Vertical.NEWS
    assert resp.provider == "serpapi"
    assert len(resp.results) > 0
    first = resp.results[0]
    assert isinstance(first, NewsResult)
    assert first.title
    assert first.url.startswith("http")
    assert first.source
    assert first.date


def test_scholar_exposes_authors_and_citations(load_fixture):
    resp = serpapi.normalize_scholar(load_fixture("serpapi_scholar.json"), "rdf")
    assert resp.vertical is Vertical.SCHOLAR
    first = resp.results[0]
    assert isinstance(first, ScholarResult)
    assert isinstance(first.authors, list)
    # The captured query is a cited paper, so at least one result has a citation count.
    assert any(r.cited_by is not None for r in resp.results)


def test_jobs_exposes_company_and_apply_options(load_fixture):
    resp = serpapi.normalize_jobs(load_fixture("serpapi_jobs.json"), "swe")
    assert resp.vertical is Vertical.JOBS
    first = resp.results[0]
    assert isinstance(first, JobResult)
    assert first.company
    assert first.location
    assert first.via
    assert isinstance(first.apply_options, list)


def test_images_normalize_to_media(load_fixture):
    resp = serpapi.normalize_images(load_fixture("serpapi_images.json"), "typewriter")
    assert resp.vertical is Vertical.IMAGES
    first = resp.results[0]
    assert isinstance(first, MediaResult)
    assert first.thumbnail
    assert first.url.startswith("http")


def test_videos_expose_duration(load_fixture):
    resp = serpapi.normalize_videos(load_fixture("serpapi_videos.json"), "rust")
    assert resp.vertical is Vertical.VIDEOS
    assert any(r.duration for r in resp.results)
    assert all(isinstance(r, MediaResult) for r in resp.results)


def test_reverse_image_normalizes(load_fixture):
    resp = serpapi.normalize_reverse_image(
        load_fixture("serpapi_reverse_image.json"), "img"
    )
    assert resp.vertical is Vertical.REVERSE_IMAGE
    assert len(resp.results) > 0
    assert all(isinstance(r, MediaResult) for r in resp.results)


def test_serpapi_generic_has_no_score(load_fixture):
    resp = serpapi.normalize_search(load_fixture("serpapi_google_live.json"), "q")
    assert resp.vertical is Vertical.SEARCH
    assert len(resp.results) > 0
    assert all(r.score is None for r in resp.results)


def test_serpapi_generic_synthetic_carries_rich_blocks(load_fixture):
    resp = serpapi.normalize_search(load_fixture("serpapi_google_generic.json"), "q")
    assert len(resp.results) == 3
    assert resp.answer_box is not None
    assert resp.knowledge_graph is not None


def test_jobs_empty_results_normalize_to_empty_list():
    resp = serpapi.normalize_jobs({}, "q")
    assert resp.results == []


def test_scholar_missing_publication_info_is_safe():
    raw = {"organic_results": [{"title": "T", "link": "http://x"}]}
    resp = serpapi.normalize_scholar(raw, "q")
    first = resp.results[0]
    assert first.authors == []
    assert first.cited_by is None


# --- Tavily ---------------------------------------------------------------------


def test_tavily_populates_score(load_fixture):
    resp = tavily.normalize_tavily(load_fixture("tavily_search.json"), "rust")
    assert resp.vertical is Vertical.SEARCH
    assert resp.provider == "tavily"
    first = resp.results[0]
    assert isinstance(first, SearchResult)
    assert first.score is not None
    assert first.snippet


def test_tavily_missing_score_is_none():
    raw = {"results": [{"title": "T", "url": "http://x", "content": "c"}]}
    resp = tavily.normalize_tavily(raw, "q")
    assert resp.results[0].score is None


# --- Firecrawl ------------------------------------------------------------------


def test_firecrawl_has_no_score(load_fixture):
    resp = firecrawl.normalize_firecrawl(load_fixture("firecrawl_search.json"), "rust")
    assert resp.vertical is Vertical.SEARCH
    assert resp.provider == "firecrawl"
    assert len(resp.results) > 0
    assert all(r.score is None for r in resp.results)
    assert resp.results[0].snippet


def test_firecrawl_reads_description_as_snippet():
    rows = [{"title": "T", "url": "http://x", "description": "desc"}]
    resp = firecrawl.normalize_firecrawl(rows, "q")
    assert resp.results[0].snippet == "desc"
