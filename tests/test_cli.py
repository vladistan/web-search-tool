"""CLI entrypoint behavior: version, help, and error→exit-code mapping."""

import sys

import pytest

from web_search_tool.__about__ import __version__
from web_search_tool.cli.main import run
from web_search_tool.core.exit_codes import ExitCode


def test_version_is_eager_and_exits_zero(cli_runner):
    result = cli_runner("--version")
    assert result.exit_code == 0
    assert __version__ in result.output
    assert "web-search-tool" in result.output


def test_no_subcommand_shows_help(cli_runner):
    result = cli_runner()
    assert result.exit_code == 0
    assert "Usage" in result.output


def test_help_lists_search_command(cli_runner):
    result = cli_runner("--help")
    assert result.exit_code == 0
    assert "search" in result.output


def test_run_maps_credential_error_to_config_exit(monkeypatch):
    monkeypatch.delenv("SERPAPI_API_KEY", raising=False)
    monkeypatch.setattr(sys, "argv", ["web-search-tool", "search", "anything"])
    with pytest.raises(SystemExit) as exc:
        run()
    assert exc.value.code == ExitCode.CONFIG_ERROR


def test_callback_passes_resolved_sentry_config_to_setup(cli_runner, monkeypatch):
    # The root callback must source Sentry config from settings (env wins here)
    # and hand the resolved values to setup_sentry — not read os.environ itself.
    dsn = "https://k@example.test/9"  # pragma: allowlist secret
    captured = {}
    monkeypatch.setattr(
        "web_search_tool.cli.main.setup_sentry",
        lambda dsn, environment, traces_sample_rate: captured.update(
            dsn=dsn, environment=environment, rate=traces_sample_rate
        ),
    )
    monkeypatch.setenv("SENTRY_DSN", dsn)
    monkeypatch.setenv("SENTRY_ENVIRONMENT", "production")
    monkeypatch.setenv("SENTRY_TRACES_SAMPLE_RATE", "0.3")

    # No subcommand still runs the root callback (invoke_without_command), then
    # prints help — enough to exercise the Sentry wiring without a network call.
    result = cli_runner()

    assert result.exit_code == 0
    assert captured["dsn"] == dsn
    assert captured["environment"] == "production"
    assert captured["rate"] == 0.3
