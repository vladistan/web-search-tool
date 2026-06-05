"""The fetch command: probe, compare, raw-html guard, escalation, no key leak."""

import sys

import pytest

from web_search_tool.cli.main import run
from web_search_tool.core.errors import FetchChainExhaustedError, UsageError
from web_search_tool.core.exit_codes import ExitCode
from web_search_tool.core.models import (
    CompareResult,
    FetchAttempt,
    FetchResult,
)


class _StubCascade:
    def __init__(self, *, one=None, compare=None, raise_exhausted=False):
        self._one = one
        self._compare = compare
        self._raise = raise_exhausted

    def run_batch(self, urls, *, order=None, timeout=20.0, surface_errors=False):
        if self._raise:
            raise FetchChainExhaustedError(
                "Fetch chain completely failed, try using agent-browser (http://x)"
            )
        return [self._one]

    def run_compare(self, url, *, timeout=20.0):
        return self._compare


def _patch_cascade(monkeypatch, cascade):
    monkeypatch.setattr(
        "web_search_tool.cli.commands.fetch.build_cascade", lambda settings: cascade
    )


def test_probe_streams_winning_content(monkeypatch, cli_runner):
    result = FetchResult(
        url="http://x", ok=True, content="# Hello\n\nbody", winner="markdownify"
    )
    _patch_cascade(monkeypatch, _StubCascade(one=result))
    out = cli_runner("fetch", "http://x", "--stdout")
    assert out.exit_code == 0
    assert "Hello" in out.stdout


def test_compare_labels_each_converter(monkeypatch, cli_runner):
    compare = CompareResult(
        url="http://x",
        attempts=[
            FetchAttempt(fetcher="markdownify", ok=True, text="GOOD"),
            FetchAttempt(fetcher="firecrawl", ok=False, failure_reason="unsupported"),
        ],
    )
    _patch_cascade(monkeypatch, _StubCascade(compare=compare))
    out = cli_runner("fetch", "http://x", "--compare")
    assert out.exit_code == 0
    assert "markdownify" in out.stdout
    assert "firecrawl" in out.stdout


def test_raw_html_with_conflicting_chain_is_usage_error(monkeypatch, cli_runner):
    _patch_cascade(monkeypatch, _StubCascade(one=None))
    out = cli_runner("fetch", "http://x", "--raw-html", "--chain", "tavily")
    assert out.exit_code != 0
    assert isinstance(out.exception, UsageError)


def test_total_failure_maps_to_escalation_exit(monkeypatch, capsys):
    _patch_cascade(monkeypatch, _StubCascade(raise_exhausted=True))
    monkeypatch.setattr(sys, "argv", ["web-search-tool", "fetch", "http://x"])
    with pytest.raises(SystemExit) as exc:
        run()
    assert exc.value.code == ExitCode.INPUT_ERROR
    assert "agent-browser" in capsys.readouterr().err


def test_fetch_error_never_leaks_keys(monkeypatch, capsys):
    for var in ("SERPAPI_API_KEY", "TAVILY_API_KEY", "FIRECRAWL_API_KEY"):
        monkeypatch.setenv(var, f"secret-{var.lower()}")
    _patch_cascade(monkeypatch, _StubCascade(raise_exhausted=True))
    monkeypatch.setattr(sys, "argv", ["web-search-tool", "fetch", "http://x"])
    with pytest.raises(SystemExit):
        run()
    captured = capsys.readouterr()
    for var in ("SERPAPI_API_KEY", "TAVILY_API_KEY", "FIRECRAWL_API_KEY"):
        assert f"secret-{var.lower()}" not in captured.out
        assert f"secret-{var.lower()}" not in captured.err
