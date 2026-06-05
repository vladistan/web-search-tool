"""The resolve command: search→cascade top-N, batch tolerance, any-success exit."""

import json
import sys

import pytest

from web_search_tool.cli.commands import resolve
from web_search_tool.cli.main import run
from web_search_tool.core.exit_codes import ExitCode
from web_search_tool.core.models import (
    EscalationSignal,
    FetchResult,
    SearchResponse,
    SearchResult,
    Vertical,
)


def _search_response(urls):
    return SearchResponse(
        vertical=Vertical.SEARCH,
        provider="serpapi",
        query="q",
        results=[SearchResult(title="t", url=u) for u in urls],
    )


def _ok(url, content="body"):
    return FetchResult(url=url, ok=True, content=content, winner="markdownify")


def _failed(url):
    return FetchResult(url=url, ok=False, escalation=EscalationSignal(url=url))


class _FakeEngine:
    def __init__(self, response):
        self._response = response

    def run(self, req):
        self.req = req
        return self._response


class _FakeCascade:
    def __init__(self, results):
        self._results = results
        self.calls = []

    def run_batch(self, urls, *, timeout=20.0, surface_errors=False):
        self.calls.append((list(urls), surface_errors))
        return self._results


def _patch(monkeypatch, response, results):
    cascade = _FakeCascade(results)
    monkeypatch.setattr(resolve, "build_engine", lambda _s: _FakeEngine(response))
    monkeypatch.setattr(resolve, "build_cascade", lambda _s: cascade)
    return cascade


def test_resolve_fetches_top_n_urls(monkeypatch, cli_runner):
    response = _search_response(["http://a", "http://b", "http://c"])
    cascade = _patch(
        monkeypatch, response, [_ok("http://a"), _ok("http://b"), _failed("http://c")]
    )
    result = cli_runner("resolve", "q", "--limit", "3", "--format", "json")
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert len(payload["data"]) == 3
    # auto-resolve mode: batch must not surface errors.
    assert cascade.calls[0] == (["http://a", "http://b", "http://c"], False)


def test_resolve_routes_selected_vertical(monkeypatch, cli_runner):
    engine = _FakeEngine(_search_response(["http://a"]))
    monkeypatch.setattr(resolve, "build_engine", lambda _s: engine)
    monkeypatch.setattr(
        resolve, "build_cascade", lambda _s: _FakeCascade([_ok("http://a")])
    )
    result = cli_runner("resolve", "q", "--vertical", "news", "--stdout")
    assert result.exit_code == 0
    assert engine.req.vertical is Vertical.NEWS


def test_resolve_mixed_success_exits_zero(monkeypatch, cli_runner):
    response = _search_response(["http://a", "http://b"])
    _patch(monkeypatch, response, [_ok("http://a"), _failed("http://b")])
    result = cli_runner("resolve", "q", "--format", "json")
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["ok"] is True
    statuses = {row["url"]: row["ok"] for row in payload["data"]}
    assert statuses == {"http://a": True, "http://b": False}


def test_resolve_stdout_streams_combined_markdown(monkeypatch, cli_runner):
    response = _search_response(["http://a"])
    _patch(monkeypatch, response, [_ok("http://a", content="# Page A")])
    result = cli_runner("resolve", "q", "--stdout")
    assert result.exit_code == 0
    assert "http://a" in result.stdout
    assert "# Page A" in result.stdout


def test_resolve_all_failed_maps_to_nonzero_exit(monkeypatch, capsys):
    response = _search_response(["http://a", "http://b"])
    _patch(monkeypatch, response, [_failed("http://a"), _failed("http://b")])
    monkeypatch.setattr(sys, "argv", ["web-search-tool", "resolve", "q", "--stdout"])
    with pytest.raises(SystemExit) as exc:
        run()
    assert exc.value.code == ExitCode.INPUT_ERROR
    # The per-URL escalations are still emitted before the non-zero exit.
    assert "agent-browser" in capsys.readouterr().out
