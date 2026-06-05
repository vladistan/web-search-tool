"""SearchEngine routing/SKIP/empty behavior and the search/vertical commands."""

import json

import pytest

from web_search_tool.core.capabilities import ProviderSpec
from web_search_tool.core.config import WebSearchSettings
from web_search_tool.core.errors import ConfigError, EmptyResultError, UsageError
from web_search_tool.core.models import (
    JobResult,
    SearchRequest,
    SearchResponse,
    SearchResult,
    Vertical,
)
from web_search_tool.providers.base import ProviderRegistry
from web_search_tool.providers.serpapi import SerpApiSearchProvider
from web_search_tool.search.engine import SearchEngine


class _StubProvider:
    def __init__(self, name, response):
        self.name = name
        self._response = response
        self.calls = []

    def search(self, req, spec):
        self.calls.append((req, spec))
        return self._response


def _engine(provider_name, response, **settings_kwargs):
    settings_kwargs.setdefault("serpapi_api_key", "k")
    settings_kwargs.setdefault("tavily_api_key", "k")
    settings_kwargs.setdefault("firecrawl_api_key", "k")
    settings = WebSearchSettings(**settings_kwargs)
    registry = ProviderRegistry()
    stub = _StubProvider(provider_name, response)
    registry.register(stub)
    return SearchEngine(registry, settings), stub


def _response(vertical=Vertical.SEARCH, provider="serpapi", results=None):
    return SearchResponse(
        vertical=vertical,
        provider=provider,
        query="q",
        results=results
        if results is not None
        else [SearchResult(title="T", url="http://x")],
    )


def test_vertical_routes_to_serpapi_with_engine():
    engine, stub = _engine("serpapi", _response(Vertical.NEWS, "serpapi"))
    resp = engine.run(SearchRequest(vertical=Vertical.NEWS, query="q"))
    assert resp.vertical is Vertical.NEWS
    _req, spec = stub.calls[0]
    assert spec.engine == "google_news"
    assert spec.results_key == "news_results"


def test_generic_search_resolves_provider_override():
    engine, stub = _engine("tavily", _response(provider="tavily"))
    engine.run(SearchRequest(vertical=Vertical.SEARCH, query="q", provider="tavily"))
    assert stub.calls[0][1].provider == "tavily"


def test_generic_search_uses_config_default():
    engine, stub = _engine(
        "firecrawl", _response(provider="firecrawl"), default_provider="firecrawl"
    )
    engine.run(SearchRequest(vertical=Vertical.SEARCH, query="q"))
    assert stub.calls[0][1].provider == "firecrawl"


def test_generic_serpapi_uses_google_engine():
    engine, stub = _engine("serpapi", _response(), default_provider="serpapi")
    engine.run(SearchRequest(vertical=Vertical.SEARCH, query="q"))
    assert stub.calls[0][1].engine == "google"


def test_unsupported_generic_provider_raises_usage_error():
    engine, _ = _engine("serpapi", _response())
    with pytest.raises(UsageError, match="not available"):
        engine.run(SearchRequest(vertical=Vertical.SEARCH, query="q", provider="bing"))


def test_empty_results_raise_not_found():
    engine, _ = _engine("serpapi", _response(Vertical.NEWS, "serpapi", results=[]))
    with pytest.raises(EmptyResultError):
        engine.run(SearchRequest(vertical=Vertical.NEWS, query="q"))


def test_limit_is_enforced_when_provider_over_returns():
    # SerpAPI verticals ignore the `num` hint and over-return; the engine caps.
    many = [SearchResult(title=f"t{i}", url=f"http://{i}") for i in range(20)]
    engine, _ = _engine("serpapi", _response(Vertical.NEWS, "serpapi", results=many))
    resp = engine.run(SearchRequest(vertical=Vertical.NEWS, query="q", limit=3))
    assert len(resp.results) == 3


def test_skip_conflict_hard_fails_before_dispatch():
    engine, stub = _engine(
        "serpapi",
        _response(Vertical.JOBS, "serpapi"),
        serpapi_api_key="SKIP",  # pragma: allowlist secret
    )
    with pytest.raises(ConfigError, match="SKIP"):
        engine.run(SearchRequest(vertical=Vertical.JOBS, query="q"))
    assert stub.calls == []  # never reached the provider


def test_missing_key_raises_before_dispatch():
    engine, stub = _engine("serpapi", _response(Vertical.NEWS), serpapi_api_key="")
    with pytest.raises(ConfigError):
        engine.run(SearchRequest(vertical=Vertical.NEWS, query="q"))
    assert stub.calls == []


# --- Command wiring (engine faked; no network) ----------------------------------


class _FakeEngine:
    def __init__(self, response):
        self._response = response

    def run(self, req):
        return self._response


def _fake_build_engine(monkeypatch, response):
    monkeypatch.setattr(
        "web_search_tool.cli.commands.search.build_engine",
        lambda settings: _FakeEngine(response),
    )


def test_search_command_emits_json(monkeypatch, cli_runner):
    _fake_build_engine(monkeypatch, _response())
    result = cli_runner("search", "q", "--format", "json")
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["command"] == "search"
    assert payload["ok"] is True
    assert payload["data"]["vertical"] == "search"


def test_search_command_default_piped_is_json(monkeypatch, cli_runner):
    _fake_build_engine(monkeypatch, _response())
    result = cli_runner("search", "q")
    assert result.exit_code == 0
    assert json.loads(result.stdout)["data"]["provider"] == "serpapi"


def test_jobs_command_emits_subtype_fields(monkeypatch, cli_runner):
    job = JobResult(title="Engineer", url="http://x", company="Acme", location="Austin")
    _fake_build_engine(monkeypatch, _response(Vertical.JOBS, "serpapi", results=[job]))
    result = cli_runner("jobs", "engineer", "--format", "json")
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["command"] == "jobs"
    # SerializeAsAny must preserve the JobResult-specific fields in the envelope.
    assert payload["data"]["results"][0]["company"] == "Acme"
    assert payload["data"]["results"][0]["location"] == "Austin"


def test_reverse_image_command_is_registered(monkeypatch, cli_runner):
    media = SearchResult(title="match", url="http://x")
    _fake_build_engine(
        monkeypatch, _response(Vertical.REVERSE_IMAGE, "serpapi", results=[media])
    )
    result = cli_runner("reverse-image", "http://img", "--format", "json")
    assert result.exit_code == 0
    assert json.loads(result.stdout)["command"] == "reverse-image"


# --- Live (opt-in) --------------------------------------------------------------


@pytest.mark.live
def test_live_serpapi_search(live_key):
    """End-to-end against the real SerpAPI (run with -m live and a real key)."""
    provider = SerpApiSearchProvider(live_key)
    req = SearchRequest(vertical=Vertical.SEARCH, query="python typer cli", limit=3)
    spec = ProviderSpec("serpapi", "google", "", False)
    response = provider.search(req, spec)
    assert response.provider == "serpapi"
    assert len(response.results) > 0
    assert response.results[0].url.startswith("http")
