"""CascadeEngine ordering, fall-through, escalation, and batch semantics."""

import pytest

from web_search_tool.core.config import WebSearchSettings
from web_search_tool.core.errors import FetchChainExhaustedError, UsageError
from web_search_tool.core.models import ESCALATION_MESSAGE, FetchAttempt
from web_search_tool.fetch.cascade import CascadeEngine, build_cascade


class _Fetcher:
    def __init__(self, name, ok, text=None, reason="boom"):
        self.name = name
        self._ok = ok
        self._text = text
        self._reason = reason
        self.called = False

    def fetch(self, url, *, min_chars, timeout):
        self.called = True
        return FetchAttempt(
            fetcher=self.name,
            ok=self._ok,
            text=self._text if self._ok else None,
            failure_reason=None if self._ok else self._reason,
        )


def test_first_success_wins_and_short_circuits():
    first = _Fetcher("a", ok=True, text="content-a")
    second = _Fetcher("b", ok=True, text="content-b")
    result = CascadeEngine([first, second]).run_one("http://x")
    assert result.ok is True
    assert result.winner == "a"
    assert result.content == "content-a"
    assert second.called is False


def test_falls_through_to_the_next_converter():
    first = _Fetcher("a", ok=False)
    second = _Fetcher("b", ok=True, text="content-b")
    result = CascadeEngine([first, second]).run_one("http://x")
    assert first.called is True
    assert result.winner == "b"
    assert result.content == "content-b"
    assert len(result.attempts) == 2


def test_total_failure_emits_escalation_with_exact_string():
    engine = CascadeEngine([_Fetcher("a", ok=False), _Fetcher("b", ok=False)])
    result = engine.run_one("http://fail")
    assert result.ok is False
    assert result.winner is None
    assert result.escalation is not None
    assert result.escalation.url == "http://fail"
    assert result.escalation.message == ESCALATION_MESSAGE
    assert result.escalation.message == (
        "Fetch chain completely failed, try using agent-browser"
    )


def test_explicit_order_is_respected():
    a = _Fetcher("a", ok=True, text="from-a")
    b = _Fetcher("b", ok=True, text="from-b")
    result = CascadeEngine([a, b]).run_one("http://x", order=["b", "a"])
    assert result.winner == "b"


def test_unknown_converter_in_order_raises_usage_error():
    engine = CascadeEngine([_Fetcher("a", ok=True, text="x")])
    with pytest.raises(UsageError, match="Unknown converter"):
        engine.run_one("http://x", order=["nope"])


def test_run_compare_runs_every_converter_including_failures():
    a = _Fetcher("a", ok=False, reason="short_content")
    b = _Fetcher("b", ok=True, text="content-b")
    compare = CascadeEngine([a, b]).run_compare("http://x")
    assert a.called and b.called
    assert [att.fetcher for att in compare.attempts] == ["a", "b"]
    assert compare.attempts[0].ok is False
    assert compare.attempts[0].failure_reason == "short_content"


def test_run_batch_surface_errors_raises_on_exhaustion():
    engine = CascadeEngine([_Fetcher("a", ok=False)])
    with pytest.raises(FetchChainExhaustedError, match="agent-browser"):
        engine.run_batch(["http://fail"], surface_errors=True)


def test_run_batch_without_surface_errors_records_and_continues():
    engine = CascadeEngine([_Fetcher("a", ok=False)])
    results = engine.run_batch(["http://fail1", "http://fail2"], surface_errors=False)
    assert len(results) == 2
    assert all(not r.ok and r.escalation is not None for r in results)


def test_build_cascade_wires_tiers_in_order():
    engine = build_cascade(WebSearchSettings())
    assert isinstance(engine, CascadeEngine)
    assert engine._default_order == ["markdownify", "tavily", "firecrawl"]


class _RecSpan:
    def __init__(self, op):
        self.op = op
        self.data = {}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def set_data(self, key, value):
        self.data[key] = value


def test_run_one_emits_tier_spans_and_records_winner(monkeypatch):
    import web_search_tool.core.monitoring as monitoring

    recorded = []

    def fake_start_span(**kwargs):
        recorded.append(_RecSpan(kwargs.get("op")))
        return recorded[-1]

    monkeypatch.setattr("sentry_sdk.start_span", fake_start_span)
    monkeypatch.setattr(monitoring, "_sentry_enabled", True)

    first = _Fetcher("a", ok=False, reason="short_content")
    second = _Fetcher("b", ok=True, text="hello")
    CascadeEngine([first, second]).run_one("http://x")

    assert [s.op for s in recorded] == ["fetch.cascade", "fetch.tier", "fetch.tier"]
    cascade_span, tier_a, tier_b = recorded
    assert cascade_span.data["winner"] == "b"
    assert tier_a.data["tier"] == "a"
    assert tier_a.data["status"] == "short_content"
    assert tier_b.data["status"] == "ok"
    assert tier_b.data["n_chars"] == 5
