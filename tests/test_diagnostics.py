"""The `test sentry` diagnostic: gated when disabled, full motions when enabled."""

import json
import sys

import pytest

import web_search_tool.core.monitoring as monitoring
from web_search_tool.cli.main import run
from web_search_tool.core.exit_codes import ExitCode


@pytest.fixture(autouse=True)
def reset_sentry_state():
    monitoring._sentry_enabled = False
    yield
    monitoring._sentry_enabled = False


def test_sentry_diagnostic_errors_when_not_configured(monkeypatch, capsys):
    # Exit-code mapping lives in run(), so drive that rather than the CliRunner.
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    monkeypatch.setattr(sys, "argv", ["web-search-tool", "test", "sentry"])
    with pytest.raises(SystemExit) as exc:
        run()
    assert exc.value.code == ExitCode.CONFIG_ERROR
    assert "not configured" in capsys.readouterr().err


def test_sentry_diagnostic_runs_full_motions_when_enabled(cli_runner, monkeypatch):
    captured = {"spans": [], "exceptions": [], "flushed": False}

    class RecSpan:
        def __init__(self, op):
            self.op = op

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def set_data(self, key, value):
            pass

    def fake_start_span(**kwargs):
        captured["spans"].append(kwargs.get("op"))
        return RecSpan(kwargs.get("op"))

    monkeypatch.setattr("sentry_sdk.start_span", fake_start_span)
    monkeypatch.setattr("sentry_sdk.start_transaction", lambda **kwargs: RecSpan("txn"))
    monkeypatch.setattr(
        "sentry_sdk.capture_exception",
        lambda error: captured["exceptions"].append(type(error).__name__) or "evt-123",
    )
    monkeypatch.setattr(
        "sentry_sdk.flush", lambda timeout=None: captured.update(flushed=True)
    )
    monkeypatch.setattr(monitoring, "_sentry_enabled", True)

    result = cli_runner("test", "sentry", "--compact")

    assert result.exit_code == 0
    payload = json.loads(result.output.strip().splitlines()[-1])
    assert payload["command"] == "test"
    assert payload["ok"] is True
    assert payload["data"]["exception_event_id"] == "evt-123"
    assert payload["data"]["flushed"] is True
    # A parent plus three descendant spans were emitted.
    assert payload["data"]["spans"] == [
        "test.workload",
        "test.db.query",
        "test.http.call",
        "test.parse",
    ]
    assert captured["exceptions"] == ["_SyntheticSentryError"]
    assert captured["flushed"] is True


def test_sentry_diagnostic_never_emits_provider_key(cli_runner, monkeypatch):
    monkeypatch.setenv("SERPAPI_API_KEY", "leaky-serp-key")
    monkeypatch.setattr(monitoring, "_sentry_enabled", True)
    monkeypatch.setattr("sentry_sdk.start_span", lambda **kwargs: _Noop())
    monkeypatch.setattr("sentry_sdk.capture_exception", lambda error: "evt-1")
    monkeypatch.setattr("sentry_sdk.flush", lambda timeout=None: None)

    result = cli_runner("test", "sentry")

    assert result.exit_code == 0
    assert "leaky-serp-key" not in result.output


class _Noop:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def set_data(self, key, value):
        pass
