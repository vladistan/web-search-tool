"""Tavily research: normalization, wait-polling semantics, run/status commands."""

import base64
import json
import sys

import pytest

from web_search_tool.cli.commands import research
from web_search_tool.cli.commands.research import poll_until_terminal
from web_search_tool.cli.main import run
from web_search_tool.core.errors import UsageError
from web_search_tool.core.exit_codes import ExitCode
from web_search_tool.core.models import ResearchTask
from web_search_tool.providers.tavily import build_file_attachments, normalize_research


def _task(status, request_id="req-1", content=None, sources=None):
    return ResearchTask(
        request_id=request_id, status=status, content=content, sources=sources or []
    )


def _clock(values):
    it = iter(values)
    return lambda: next(it)


# --- normalization --------------------------------------------------------------


def test_normalize_research_numbers_sources():
    raw = {
        "request_id": "r1",
        "status": "completed",
        "content": "# Report",
        "sources": [{"title": "T", "url": "http://a"}, {"url": "http://b"}],
    }
    task = normalize_research(raw, "r1", model="mini")
    assert task.request_id == "r1"
    assert task.status == "completed"
    assert task.model == "mini"
    assert [s.n for s in task.sources] == [1, 2]
    assert task.sources[0].title == "T"
    assert task.sources[1].title is None


def test_normalize_research_falls_back_to_given_request_id():
    task = normalize_research({"status": "pending"}, "fallback-id")
    assert task.request_id == "fallback-id"


# --- poll loop ------------------------------------------------------------------


def test_poll_returns_on_terminal_status():
    statuses = iter(["running", "completed"])
    calls = []

    def fetch(_rid):
        return _task(next(statuses))

    task, timed_out = poll_until_terminal(
        fetch,
        "req-1",
        interval=5,
        max_wait=100,
        sleep=lambda _s: calls.append("slept"),
        monotonic=_clock([0, 1, 2, 3]),
    )
    assert task.status == "completed"
    assert timed_out is False
    assert calls == ["slept"]  # slept once between the two polls


def test_poll_times_out_when_deadline_passes():
    task, timed_out = poll_until_terminal(
        lambda _rid: _task("running"),
        "req-1",
        interval=5,
        max_wait=10,
        sleep=lambda _s: None,
        monotonic=_clock([0, 20]),  # deadline=10; second read 20 → over
    )
    assert task.status == "running"
    assert timed_out is True


def test_poll_stops_immediately_on_terminal_failure():
    slept = []
    task, timed_out = poll_until_terminal(
        lambda _rid: _task("failed"),
        "req-1",
        interval=5,
        max_wait=300,
        sleep=lambda _s: slept.append(1),
        monotonic=_clock([0, 1]),
    )
    assert task.status == "failed"
    assert timed_out is False
    assert slept == []  # no hang to max-wait


# --- commands -------------------------------------------------------------------


class _StubClient:
    def __init__(self, *, launch=None, status=None):
        self._launch = launch
        self._status = status
        self.launch_files = None

    def launch(self, query, *, model, files=None):
        self.launch_files = files
        return self._launch

    def status(self, request_id):
        return self._status


def _patch_client(monkeypatch, client):
    monkeypatch.setenv("TAVILY_API_KEY", "k")
    monkeypatch.setattr(research, "TavilyResearchClient", lambda _key: client)


def test_research_run_returns_request_id(monkeypatch, cli_runner):
    _patch_client(monkeypatch, _StubClient(launch=_task("pending", "req-xyz")))
    result = cli_runner("research", "run", "history of CRISPR", "--format", "json")
    assert result.exit_code == 0
    assert json.loads(result.stdout)["data"]["request_id"] == "req-xyz"


def test_research_status_emits_completed_report(monkeypatch, cli_runner):
    completed = _task("completed", "req-1", content="# Findings", sources=None)
    _patch_client(monkeypatch, _StubClient(status=completed))
    result = cli_runner("research", "status", "req-1", "--format", "json")
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["data"]["status"] == "completed"
    assert payload["data"]["content"] == "# Findings"


def test_build_file_attachments_base64_encodes(tmp_path):
    note = tmp_path / "ctx.md"
    note.write_text("background notes")
    [attachment] = build_file_attachments([note])
    assert attachment["name"] == "ctx.md"
    assert attachment["type"] == "base64"
    assert base64.b64decode(attachment["data"]).decode() == "background notes"


def test_build_file_attachments_rejects_unsupported_extension(tmp_path):
    bad = tmp_path / "doc.pdf"
    bad.write_bytes(b"%PDF")
    with pytest.raises(UsageError, match="Unsupported"):
        build_file_attachments([bad])


def test_build_file_attachments_rejects_too_many(tmp_path):
    paths = []
    for i in range(6):
        p = tmp_path / f"f{i}.txt"
        p.write_text("x")
        paths.append(p)
    with pytest.raises(UsageError, match="At most"):
        build_file_attachments(paths)


def test_research_run_attaches_files(monkeypatch, cli_runner, tmp_path):
    note = tmp_path / "context.md"
    note.write_text("# Background")
    stub = _StubClient(launch=_task("pending", "req-f"))
    _patch_client(monkeypatch, stub)
    result = cli_runner("research", "run", "q", "--file", str(note), "--format", "json")
    assert result.exit_code == 0
    assert stub.launch_files is not None
    assert stub.launch_files[0]["name"] == "context.md"


def test_research_wait_timeout_maps_to_timeout_exit(monkeypatch, capsys):
    _patch_client(monkeypatch, _StubClient(launch=_task("pending", "req-T")))
    monkeypatch.setattr(
        research,
        "poll_until_terminal",
        lambda *a, **k: (_task("running", "req-T"), True),
    )
    monkeypatch.setattr(
        sys, "argv", ["web-search-tool", "research", "run", "q", "--wait"]
    )
    with pytest.raises(SystemExit) as exc:
        run()
    assert exc.value.code == ExitCode.TIMEOUT
    assert "req-T" in capsys.readouterr().err
