"""Slug sanitization and collision-safe path building under a frozen clock."""

from datetime import datetime
from pathlib import Path

from web_search_tool.sink.slug import build_slug_path, slugify_token

_CLOCK = datetime(2026, 1, 2, 3, 4, 5)  # noqa: DTZ001 (fixed clock for determinism)


def test_slugify_lowercases_and_dashes():
    assert slugify_token("Hello, World!") == "hello-world"


def test_slugify_collapses_runs_and_strips():
    assert slugify_token("  Rust   Async!! ") == "rust-async"


def test_slugify_empty_becomes_untitled():
    assert slugify_token("!!!") == "untitled"


def test_slugify_bounds_length():
    assert len(slugify_token("a" * 200)) <= 40


def test_build_path_uses_timestamp_and_token():
    path = build_slug_path(
        "Rust Async", now=_CLOCK, out_dir=Path("/tmp"), exists=lambda _p: False
    )
    assert path == Path("/tmp/20260102T030405-rust-async.md")


def test_build_path_suffixes_on_collision():
    seen = {Path("/tmp/20260102T030405-q.md")}
    path = build_slug_path(
        "q", now=_CLOCK, out_dir=Path("/tmp"), exists=lambda p: p in seen
    )
    assert path == Path("/tmp/20260102T030405-q-1.md")
