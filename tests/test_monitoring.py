"""Logging must go to stderr only, and API key values must be redacted."""

import pytest

import web_search_tool.core.monitoring as monitoring
from web_search_tool.core.monitoring import (
    get_logger,
    redact_secrets,
    sentry_enabled,
    setup_logging,
    setup_sentry,
    span,
)


@pytest.fixture(autouse=True)
def reset_sentry_state():
    # The enabled flag is process-global; isolate every test from the others.
    monitoring._sentry_enabled = False
    yield
    monitoring._sentry_enabled = False


def test_logs_go_to_stderr_not_stdout(capsys):
    setup_logging()
    get_logger("test").info("hello world")
    captured = capsys.readouterr()
    assert "hello world" in captured.err
    assert captured.out == ""


def test_redaction_strips_key_values(monkeypatch):
    monkeypatch.setenv("SERPAPI_API_KEY", "super-secret-serp")
    event = redact_secrets(None, "info", {"event": "calling super-secret-serp now"})
    assert "super-secret-serp" not in event["event"]
    assert "REDACTED" in event["event"]


def test_redaction_ignores_skip_sentinel(monkeypatch):
    # "SKIP" is not a secret; it must not be treated as one to redact.
    monkeypatch.setenv("SERPAPI_API_KEY", "SKIP")
    event = redact_secrets(None, "info", {"event": "provider set to SKIP"})
    assert event["event"] == "provider set to SKIP"


def test_redaction_in_emitted_log(monkeypatch, capsys):
    monkeypatch.setenv("FIRECRAWL_API_KEY", "fc-leak-me")
    setup_logging()
    get_logger().warning("request used key fc-leak-me")
    captured = capsys.readouterr()
    assert "fc-leak-me" not in captured.err
    assert "fc-leak-me" not in captured.out


def test_sentry_noop_without_dsn():
    # With no DSN the call is a pure no-op: it returns None, never raises, and
    # leaves monitoring disabled (no SDK init required).
    assert setup_sentry(None) is None
    assert sentry_enabled() is False


def test_setup_sentry_initializes_with_configured_sample_rate(monkeypatch):
    captured = {}

    def fake_init(**kwargs):
        captured.update(kwargs)

    monkeypatch.setattr("sentry_sdk.init", fake_init)
    setup_sentry(
        "https://k@example.test/1",  # pragma: allowlist secret
        environment="staging",
        traces_sample_rate=0.5,
    )
    assert sentry_enabled() is True
    assert captured["traces_sample_rate"] == 0.5
    assert captured["environment"] == "staging"
    assert captured["send_default_pii"] is False
    # httpx auto-instrumentation is wired so outbound calls appear as spans.
    integration_names = [type(i).__name__ for i in captured["integrations"]]
    assert "HttpxIntegration" in integration_names


def test_span_is_noop_when_sentry_disabled():
    # Disabled: the helper must yield without touching the SDK at all.
    with span("provider.search", "serpapi", provider="serpapi") as current:
        assert current is None


def test_span_attaches_non_secret_data_when_enabled(monkeypatch):
    recorded = {}

    class FakeSpan:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def set_data(self, key, value):
            recorded[key] = value

    monkeypatch.setattr("sentry_sdk.start_span", lambda **kwargs: FakeSpan())
    monitoring._sentry_enabled = True
    with span("fetch.tier", "markdownify", tier="markdownify", n_chars=42, status=None):
        pass
    assert recorded == {"tier": "markdownify", "n_chars": 42}  # None dropped


def test_invocation_transaction_none_when_disabled():
    assert monitoring.invocation_transaction("search") is None


def test_capture_exception_and_flush_are_noops_when_disabled():
    # Disabled: neither touches the SDK; capture returns None, flush returns None.
    assert monitoring.capture_exception(ValueError("x")) is None
    assert monitoring.flush() is None


def test_span_redacts_secret_values_as_defense_in_depth(monkeypatch):
    # Even if a caller mistakenly passes a key value, it must never reach a span.
    monkeypatch.setenv("SERPAPI_API_KEY", "leaky-key-value")
    recorded = {}

    class FakeSpan:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def set_data(self, key, value):
            recorded[key] = value

    monkeypatch.setattr("sentry_sdk.start_span", lambda **kwargs: FakeSpan())
    monitoring._sentry_enabled = True
    with span("provider.search", "serpapi", url="https://x/?token=leaky-key-value"):
        pass
    assert "leaky-key-value" not in recorded["url"]
    assert "REDACTED" in recorded["url"]
