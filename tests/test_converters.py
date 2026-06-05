"""Converter adapters: local markdownify over mocked HTTP; key/unsupported guards."""

import httpx

from web_search_tool.fetch.firecrawl_scrape import (
    FirecrawlScrapeFetcher,
    _looks_unsupported,
)
from web_search_tool.fetch.local import MarkdownifyFetcher
from web_search_tool.fetch.tavily_extract import TavilyExtractFetcher


class _FakeResponse:
    def __init__(self, status_code, text):
        self.status_code = status_code
        self.text = text


class _FakeClient:
    def __init__(self, result):
        self._result = result

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False

    def get(self, _url):
        if isinstance(self._result, Exception):
            raise self._result
        return self._result


def _patch_client(monkeypatch, result):
    monkeypatch.setattr(
        "web_search_tool.fetch.local.build_client",
        lambda timeout=20: _FakeClient(result),
    )


def test_local_converts_html_to_markdown(monkeypatch):
    html = "<h1>Title</h1>" + "<p>" + ("word " * 100) + "</p>"
    _patch_client(monkeypatch, _FakeResponse(200, html))
    attempt = MarkdownifyFetcher().fetch("http://x", min_chars=200, timeout=20)
    assert attempt.ok is True
    assert "Title" in attempt.text


def test_local_hard_http_status_fails(monkeypatch):
    _patch_client(monkeypatch, _FakeResponse(404, "not found"))
    attempt = MarkdownifyFetcher().fetch("http://x", min_chars=200, timeout=20)
    assert attempt.ok is False
    assert attempt.failure_reason == "http_404"


def test_local_timeout_is_soft_failure(monkeypatch):
    _patch_client(monkeypatch, httpx.TimeoutException("slow"))
    attempt = MarkdownifyFetcher().fetch("http://x", min_chars=200, timeout=20)
    assert attempt.ok is False
    assert attempt.failure_reason == "timeout"


def test_local_network_error_is_soft_failure(monkeypatch):
    _patch_client(monkeypatch, httpx.ConnectError("refused"))
    attempt = MarkdownifyFetcher().fetch("http://x", min_chars=200, timeout=20)
    assert attempt.ok is False
    assert attempt.failure_reason == "network"


def test_tavily_extract_without_key_is_soft_failure():
    attempt = TavilyExtractFetcher("").fetch("http://x", min_chars=200, timeout=20)
    assert attempt.ok is False
    assert attempt.failure_reason == "no_key"


def test_firecrawl_skip_key_is_soft_failure():
    attempt = FirecrawlScrapeFetcher("SKIP").fetch(
        "http://x", min_chars=200, timeout=20
    )
    assert attempt.ok is False
    assert attempt.failure_reason == "no_key"


def test_unsupported_detection():
    assert _looks_unsupported(Exception("This website is not supported")) is True
    assert _looks_unsupported(Exception("rate limited")) is False
