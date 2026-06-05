"""Config precedence, env prefixing, TOML loading, and the SKIP sentinel."""

from pathlib import Path

import pytest

from web_search_tool.core.config import (
    WebSearchSettings,
    _TomlConfigSource,
    get_settings,
)
from web_search_tool.core.errors import ConfigError, CredentialError

# Every env var that could leak in from the developer's real environment.
_MANAGED_ENV = (
    "SEARCH_TOOL_DEFAULT_PROVIDER",
    "SEARCH_TOOL_TIMEOUT",
    "SEARCH_TOOL_DEFAULT_FORMAT",
    "TAVILY_API_KEY",
    "FIRECRAWL_API_KEY",
    "SERPAPI_API_KEY",
    "SENTRY_DSN",
    "SENTRY_ENVIRONMENT",
    "SENTRY_TRACES_SAMPLE_RATE",
)
# WEB_SEARCH_TOOL_CONFIG is owned by the autouse `_isolate_user_config` fixture
# in conftest.py, which points it at a nonexistent path for every test.


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    """Isolate each test from ambient provider/tool env vars."""
    for var in _MANAGED_ENV:
        monkeypatch.delenv(var, raising=False)


def test_defaults_apply_with_no_env_or_file():
    settings = WebSearchSettings()
    assert settings.default_provider == "serpapi"
    assert settings.timeout == 20


def test_env_overrides_default(monkeypatch):
    monkeypatch.setenv("SEARCH_TOOL_TIMEOUT", "30")
    monkeypatch.setenv("SEARCH_TOOL_DEFAULT_PROVIDER", "tavily")
    settings = WebSearchSettings()
    assert settings.timeout == 30
    assert settings.default_provider == "tavily"


def test_flag_overrides_env(monkeypatch):
    monkeypatch.setenv("SEARCH_TOOL_DEFAULT_PROVIDER", "tavily")
    settings = get_settings(default_provider="firecrawl")
    assert settings.default_provider == "firecrawl"


def test_config_file_below_env(monkeypatch, tmp_path):
    config = tmp_path / "config.toml"
    config.write_text('[search]\ndefault_provider = "firecrawl"\ntimeout = 99\n')
    monkeypatch.setenv("WEB_SEARCH_TOOL_CONFIG", str(config))

    # File supplies values when env is absent.
    from_file = WebSearchSettings()
    assert from_file.default_provider == "firecrawl"
    assert from_file.timeout == 99

    # Env wins over the file.
    monkeypatch.setenv("SEARCH_TOOL_DEFAULT_PROVIDER", "tavily")
    assert WebSearchSettings().default_provider == "tavily"


def test_provider_keys_use_bare_env_names(monkeypatch):
    monkeypatch.setenv("SERPAPI_API_KEY", "serp-123")  # pragma: allowlist secret
    monkeypatch.setenv("TAVILY_API_KEY", "tav-456")  # pragma: allowlist secret
    settings = WebSearchSettings()
    assert settings.serpapi_api_key == "serp-123"  # pragma: allowlist secret
    assert settings.tavily_api_key == "tav-456"  # pragma: allowlist secret


def test_skip_sentinel_opts_provider_out(monkeypatch):
    monkeypatch.setenv("SERPAPI_API_KEY", "SKIP")
    settings = WebSearchSettings()
    assert settings.is_skipped("serpapi") is True
    with pytest.raises(ConfigError, match="disabled"):
        settings.require_provider_key("serpapi")


def test_missing_key_raises_credential_error():
    settings = WebSearchSettings()
    with pytest.raises(CredentialError, match="Missing API key"):
        settings.require_provider_key("serpapi")


def test_present_key_is_returned(monkeypatch):
    monkeypatch.setenv("SERPAPI_API_KEY", "real-key")
    assert WebSearchSettings().require_provider_key("serpapi") == "real-key"


def test_default_config_path_is_used_when_override_unset(monkeypatch, tmp_path):
    # No explicit override → the default ~/.config/web-search-tool/config.toml is
    # consulted. Point HOME at a temp dir holding both a [search] and [keys] table.
    monkeypatch.delenv("WEB_SEARCH_TOOL_CONFIG", raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    config_dir = tmp_path / ".config" / "web-search-tool"
    config_dir.mkdir(parents=True)
    (config_dir / "config.toml").write_text(
        '[search]\ndefault_provider = "firecrawl"\n'
        '[keys]\nserpapi_api_key = "from-file"\n'  # pragma: allowlist secret
    )
    settings = WebSearchSettings()
    assert settings.default_provider == "firecrawl"
    assert settings.serpapi_api_key == "from-file"  # pragma: allowlist secret


def test_default_config_path_absent_falls_back_to_defaults(monkeypatch, tmp_path):
    # Override unset and no file at the default location → built-in defaults.
    monkeypatch.delenv("WEB_SEARCH_TOOL_CONFIG", raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert WebSearchSettings().default_provider == "serpapi"


def test_toml_source_get_field_value_is_inert():
    # The source flattens whole tables in __call__; the per-field hook is unused.
    source = _TomlConfigSource(WebSearchSettings)
    assert source.get_field_value(None, "default_provider") == (
        None,
        "default_provider",
        False,
    )


def test_provider_key_unknown_provider_raises():
    with pytest.raises(ConfigError, match="Unknown provider"):
        WebSearchSettings().provider_key("bogus")


def test_monitoring_fields_default_when_unset():
    settings = WebSearchSettings()
    assert settings.sentry_dsn is None
    assert settings.sentry_environment == "local"
    assert settings.sentry_traces_sample_rate == 1.0


def test_bare_sentry_dsn_env_resolves_dsn(monkeypatch):
    # Backward compat: the conventional SENTRY_DSN (no SEARCH_TOOL_ prefix) wins.
    dsn = "https://k@example.test/1"  # pragma: allowlist secret
    monkeypatch.setenv("SENTRY_DSN", dsn)
    assert WebSearchSettings().sentry_dsn == dsn


def test_sentry_environment_and_sample_rate_env_resolve(monkeypatch):
    monkeypatch.setenv("SENTRY_ENVIRONMENT", "production")
    monkeypatch.setenv("SENTRY_TRACES_SAMPLE_RATE", "0.25")
    settings = WebSearchSettings()
    assert settings.sentry_environment == "production"
    assert settings.sentry_traces_sample_rate == 0.25


def test_monitoring_table_flattens_onto_settings(monkeypatch, tmp_path):
    config = tmp_path / "config.toml"
    config.write_text(
        "[monitoring]\n"
        'sentry_dsn = "https://k@example.test/2"\n'  # pragma: allowlist secret
        'sentry_environment = "staging"\n'
        "sentry_traces_sample_rate = 0.5\n"
    )
    monkeypatch.setenv("WEB_SEARCH_TOOL_CONFIG", str(config))
    settings = WebSearchSettings()
    assert settings.sentry_dsn == "https://k@example.test/2"  # pragma: allowlist secret
    assert settings.sentry_environment == "staging"
    assert settings.sentry_traces_sample_rate == 0.5


def test_env_dsn_beats_monitoring_file_value(monkeypatch, tmp_path):
    file_dsn = "https://k@example.test/file"  # pragma: allowlist secret
    env_dsn = "https://k@example.test/env"  # pragma: allowlist secret
    config = tmp_path / "config.toml"
    config.write_text(f'[monitoring]\nsentry_dsn = "{file_dsn}"\n')
    monkeypatch.setenv("WEB_SEARCH_TOOL_CONFIG", str(config))
    monkeypatch.setenv("SENTRY_DSN", env_dsn)
    assert WebSearchSettings().sentry_dsn == env_dsn


def test_missing_monitoring_table_leaves_defaults(monkeypatch, tmp_path):
    config = tmp_path / "config.toml"
    config.write_text('[search]\ndefault_provider = "tavily"\n')
    monkeypatch.setenv("WEB_SEARCH_TOOL_CONFIG", str(config))
    settings = WebSearchSettings()
    assert settings.default_provider == "tavily"
    assert settings.sentry_dsn is None
    assert settings.sentry_environment == "local"
    assert settings.sentry_traces_sample_rate == 1.0
