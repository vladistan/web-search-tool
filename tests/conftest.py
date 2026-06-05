"""Shared pytest fixtures for web-search-tool.

CliRunner fixtures mirror the tsdb-tool convention. ``live_key`` gates opt-in
``@pytest.mark.live`` tests that require a real ``SERPAPI_API_KEY``.
"""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from typer.testing import CliRunner

from web_search_tool.cli.main import app

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def _isolate_user_config(monkeypatch, tmp_path):
    """Point config discovery at a nonexistent path so tests never read the
    developer's real ~/.config/web-search-tool/config.toml. Tests that need a
    config file override WEB_SEARCH_TOOL_CONFIG themselves."""
    monkeypatch.setenv("WEB_SEARCH_TOOL_CONFIG", str(tmp_path / "no-such-config.toml"))


@pytest.fixture
def runner():
    return CliRunner()


@pytest.fixture
def cli_runner(runner):
    def invoke(*args, **kwargs):
        return runner.invoke(app, list(args), **kwargs)

    return invoke


@pytest.fixture
def temp_dir():
    with TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def load_fixture():
    def _load(name):
        with open(FIXTURES_DIR / name, "rb") as f:
            return json.load(f)

    return _load


@pytest.fixture
def serpapi_google_raw(load_fixture):
    return load_fixture("serpapi_google_generic.json")


@pytest.fixture
def serpapi_google_live_raw(load_fixture):
    """A real SerpAPI google response captured at Stop 1 (key scrubbed)."""
    return load_fixture("serpapi_google_live.json")


@pytest.fixture
def live_key():
    """Return SERPAPI_API_KEY or skip the test when it is unset/SKIP."""
    key = os.environ.get("SERPAPI_API_KEY", "")
    if not key or key == "SKIP":
        pytest.skip("SERPAPI_API_KEY not set; skipping live test")
    return key
