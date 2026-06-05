"""Typed configuration via pydantic-settings.

Precedence (highest to lowest): CLI flags > environment variables > TOML
config file > built-in defaults. Tool settings use the ``SEARCH_TOOL_`` env
prefix; the three provider keys use their conventional bare names
(``TAVILY_API_KEY``, ``FIRECRAWL_API_KEY``, ``SERPAPI_API_KEY``).

A provider key value of ``"SKIP"`` is a sentinel: it opts that provider out of
launch validation instead of failing when the key is absent.
"""

from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import Any

from pydantic import AliasChoices, Field
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)

from web_search_tool.core.errors import ConfigError, CredentialError

# Sentinel value that opts a provider out of credential validation.
SKIP = "SKIP"

# Maps a provider name to the settings field holding its API key.
_PROVIDER_KEY_FIELDS: dict[str, str] = {
    "tavily": "tavily_api_key",
    "firecrawl": "firecrawl_api_key",
    "serpapi": "serpapi_api_key",
}


def _find_config_file() -> Path | None:
    """Locate the TOML config file.

    An explicit ``WEB_SEARCH_TOOL_CONFIG`` is authoritative: when set, only that
    path is consulted (no silent fallback to the default location if it is
    missing). When unset, the default ``~/.config`` location is used if present.
    """
    override = os.environ.get("WEB_SEARCH_TOOL_CONFIG")
    if override is not None:
        path = Path(override)
        return path if path.exists() else None
    default = Path.home() / ".config" / "web-search-tool" / "config.toml"
    return default if default.exists() else None


class _TomlConfigSource(PydanticBaseSettingsSource):
    """Load settings from the TOML config file (lowest priority above defaults).

    The ``[search]`` table supplies tool settings and the optional ``[keys]``
    table supplies provider keys; both are flattened onto the settings fields.
    """

    def get_field_value(self, field: Any, field_name: str) -> tuple[Any, str, bool]:
        return None, field_name, False

    def __call__(self) -> dict[str, Any]:
        path = _find_config_file()
        if not path:
            return {}
        with open(path, "rb") as f:
            data = tomllib.load(f)
        result: dict[str, Any] = {}
        if isinstance(data.get("search"), dict):
            result.update(data["search"])
        if isinstance(data.get("keys"), dict):
            result.update(data["keys"])
        if isinstance(data.get("monitoring"), dict):
            result.update(data["monitoring"])
        return result


class WebSearchSettings(BaseSettings):
    """Resolved configuration for a single CLI invocation."""

    default_provider: str = "serpapi"
    timeout: int = 20
    default_format: str | None = None

    tavily_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("tavily_api_key", "TAVILY_API_KEY"),
    )
    firecrawl_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("firecrawl_api_key", "FIRECRAWL_API_KEY"),
    )
    serpapi_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("serpapi_api_key", "SERPAPI_API_KEY"),
    )

    # Observability. These use their conventional bare names (no SEARCH_TOOL_
    # prefix) so existing `export SENTRY_DSN=...` usage keeps working; the
    # AliasChoices also let the flattened [monitoring] TOML table populate them.
    sentry_dsn: str | None = Field(
        default=None,
        validation_alias=AliasChoices("sentry_dsn", "SENTRY_DSN"),
    )
    sentry_environment: str = Field(
        default="local",
        validation_alias=AliasChoices("sentry_environment", "SENTRY_ENVIRONMENT"),
    )
    sentry_traces_sample_rate: float = Field(
        default=1.0,
        validation_alias=AliasChoices(
            "sentry_traces_sample_rate", "SENTRY_TRACES_SAMPLE_RATE"
        ),
    )

    model_config = SettingsConfigDict(
        env_prefix="SEARCH_TOOL_",
        extra="ignore",
        populate_by_name=True,
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,  # noqa: ARG003 (pydantic source-override contract)
        file_secret_settings: PydanticBaseSettingsSource,  # noqa: ARG003 (pydantic source-override contract)
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        # Order encodes precedence: init (CLI flags) > env > TOML file > defaults.
        return (init_settings, env_settings, _TomlConfigSource(settings_cls))

    def provider_key(self, provider: str) -> str:
        """Return the raw configured key value for ``provider``."""
        field = _PROVIDER_KEY_FIELDS.get(provider)
        if field is None:
            msg = f"Unknown provider: {provider!r}"
            raise ConfigError(msg)
        return str(getattr(self, field))

    def is_skipped(self, provider: str) -> bool:
        """True when the provider's key is the explicit SKIP sentinel."""
        return self.provider_key(provider) == SKIP

    def require_provider_key(self, provider: str) -> str:
        """Return a usable key for ``provider`` or raise with remediation.

        A SKIP sentinel raises :class:`ConfigError` (the provider was opted
        out); a missing key raises :class:`CredentialError`.
        """
        key = self.provider_key(provider)
        if key == SKIP:
            env_var = f"{provider.upper()}_API_KEY"
            msg = (
                f"Provider {provider!r} is disabled ({env_var}=SKIP). "
                f"Unset {env_var} or set it to a real key to use this command."
            )
            raise ConfigError(msg)
        if not key:
            env_var = f"{provider.upper()}_API_KEY"
            msg = (
                f"Missing API key for provider {provider!r}. "
                f"Set {env_var} in your environment or config file, "
                f"or set it to 'SKIP' to opt out."
            )
            raise CredentialError(msg)
        return key


def get_settings(**overrides: Any) -> WebSearchSettings:
    """Build settings, injecting CLI flag ``overrides`` as the top-precedence layer.

    ``None`` overrides are dropped so unset flags fall through to env/config.
    """
    init_kwargs = {k: v for k, v in overrides.items() if v is not None}
    return WebSearchSettings(**init_kwargs)
