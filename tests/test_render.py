"""Sink rendering: JSON serialization and the TTY table surface."""

import json

from web_search_tool.core.models import Envelope, SearchResponse, SearchResult, Vertical
from web_search_tool.sink.render import emit, render_json


def _envelope(results=None):
    response = SearchResponse(
        vertical=Vertical.SEARCH,
        provider="serpapi",
        query="python typer",
        results=results
        if results is not None
        else [SearchResult(title="Typer", url="http://typer", snippet="cli")],
    )
    return Envelope(command="search", ok=True, data=response)


def test_render_json_compact_has_no_whitespace():
    out = render_json(_envelope(), compact=True)
    assert ", " not in out
    assert json.loads(out)["command"] == "search"


def test_render_json_pretty_is_indented():
    out = render_json(_envelope())
    assert "\n  " in out


def test_emit_table_writes_titles_to_stdout(capsys):
    emit(_envelope(), "table")
    captured = capsys.readouterr()
    assert "Typer" in captured.out
    assert "python typer" in captured.out


def test_emit_table_tolerates_missing_snippet(capsys):
    emit(_envelope([SearchResult(title="NoSnippet", url="http://x")]), "table")
    captured = capsys.readouterr()
    assert "NoSnippet" in captured.out


def test_emit_json_for_non_search_payload(capsys):
    emit(Envelope(command="ping", ok=True, data={"pong": True}), "table")
    captured = capsys.readouterr()
    # A non-SearchResponse payload falls back to JSON even when table is asked.
    assert json.loads(captured.out)["data"] == {"pong": True}
