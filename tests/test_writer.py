"""Content sink: paging/cap application, stdout-vs-file routing, compare output."""

import json

from web_search_tool.core.models import (
    CompareResult,
    Envelope,
    FetchAttempt,
    FetchResult,
)
from web_search_tool.sink.writer import OutputOptions, emit_compare, emit_fetch


def _fetch_env(content="body", url="http://x", ok=True):
    return Envelope(
        command="fetch",
        ok=True,
        data=FetchResult(url=url, ok=ok, content=content, winner="markdownify"),
    )


def test_emit_fetch_json_carries_content(capsys):
    emit_fetch(_fetch_env("hello"), OutputOptions(format="json"))
    payload = json.loads(capsys.readouterr().out)
    assert payload["data"]["content"] == "hello"
    assert payload["command"] == "fetch"


def test_emit_fetch_stdout_streams_markdown(capsys):
    emit_fetch(_fetch_env("hello world"), OutputOptions(stdout=True))
    assert "hello world" in capsys.readouterr().out


def test_emit_fetch_writes_a_slug_file(tmp_path, capsys):
    path = emit_fetch(
        _fetch_env("filebody", url="http://example.com/page"),
        OutputOptions(out_dir=tmp_path),
    )
    assert path is not None
    assert path.exists()
    assert path.read_text() == "filebody"
    assert str(path) in capsys.readouterr().out


def test_emit_fetch_applies_cap_and_paging(capsys):
    emit_fetch(_fetch_env("a" * 100), OutputOptions(format="json", max_bytes=10))
    payload = json.loads(capsys.readouterr().out)
    assert payload["data"]["truncated"] is True
    assert payload["truncated"] is True
    assert payload["data"]["next_offset"] == 10
    assert "TRUNCATED" in payload["data"]["content"]


def test_emit_compare_json_lists_all_attempts(capsys):
    compare = CompareResult(
        url="http://x",
        attempts=[
            FetchAttempt(fetcher="a", ok=True, text="t"),
            FetchAttempt(fetcher="b", ok=False, failure_reason="short_content"),
        ],
    )
    emit_compare(
        Envelope(command="fetch", ok=True, data=compare), OutputOptions(format="json")
    )
    payload = json.loads(capsys.readouterr().out)
    assert len(payload["data"]["attempts"]) == 2


def test_emit_compare_markdown_labels_each_converter(capsys):
    compare = CompareResult(
        url="http://x",
        attempts=[
            FetchAttempt(fetcher="markdownify", ok=True, text="GOOD"),
            FetchAttempt(fetcher="firecrawl", ok=False, failure_reason="unsupported"),
        ],
    )
    emit_compare(Envelope(command="fetch", ok=True, data=compare), OutputOptions())
    out = capsys.readouterr().out
    assert "markdownify" in out
    assert "GOOD" in out
    assert "firecrawl" in out
    assert "unsupported" in out
