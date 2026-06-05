"""The soft-failure classify rule: short content, hard HTTP, unsupported."""

import pytest

from web_search_tool.fetch.base import classify, make_attempt

_LONG = "x" * 250


def test_adequate_content_and_200_is_ok():
    ok, reason = classify(_LONG, 200)
    assert ok is True
    assert reason is None


def test_short_content_fails():
    ok, reason = classify("too short", 200)
    assert ok is False
    assert reason == "short_content"


def test_empty_content_fails_as_short():
    ok, reason = classify(None, 200)
    assert ok is False
    assert reason == "short_content"


@pytest.mark.parametrize("status", [401, 403, 404, 410, 500, 502, 503])
def test_hard_http_statuses_fail(status):
    ok, reason = classify(_LONG, status)
    assert ok is False
    assert reason == f"http_{status}"


def test_unsupported_takes_precedence_over_content():
    ok, reason = classify(_LONG, 200, unsupported=True)
    assert ok is False
    assert reason == "unsupported"


def test_soft_http_status_with_good_content_is_ok():
    # 200 with adequate content passes; 3xx redirects are followed upstream.
    ok, _ = classify(_LONG, 200)
    assert ok is True


def test_make_attempt_drops_text_on_failure():
    attempt = make_attempt("markdownify", "short", 200)
    assert attempt.ok is False
    assert attempt.text is None
    assert attempt.failure_reason == "short_content"


def test_make_attempt_keeps_text_on_success():
    attempt = make_attempt("markdownify", _LONG, 200)
    assert attempt.ok is True
    assert attempt.text == _LONG
