"""Global CLI options and their merge into settings.

The root callback stashes a :class:`GlobalOptions` on ``ctx.obj``; commands call
:func:`build_settings` to fold those flags into :class:`WebSearchSettings` as the
top-precedence layer (flag > env > config > default).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import TYPE_CHECKING

from web_search_tool.core.config import WebSearchSettings, get_settings

if TYPE_CHECKING:
    from pathlib import Path


@dataclass
class GlobalOptions:
    """Root-level flags shared by every command."""

    verbose: bool = False
    provider: str | None = None
    format: str | None = None
    compact: bool = False
    config_file: Path | None = None


def build_settings(opts: GlobalOptions) -> WebSearchSettings:
    """Build settings with the global flags injected as overrides.

    A ``--config`` path is exported to the env var the TOML source reads so the
    file layer participates in precedence.
    """
    if opts.config_file is not None:
        os.environ["WEB_SEARCH_TOOL_CONFIG"] = str(opts.config_file)
    return get_settings(
        default_provider=opts.provider,
        default_format=opts.format,
    )
