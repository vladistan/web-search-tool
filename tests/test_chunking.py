"""Byte-offset paging then size-cap truncation — boundary math, fully covered."""

from web_search_tool.core.chunking import TRUNCATION_MARKER, chunk


def test_no_cap_no_offset_returns_full_content():
    result = chunk("hello world")
    assert result.content == "hello world"
    assert result.truncated is False
    assert result.next_offset is None
    assert result.has_more is False


def test_offset_slices_from_the_window_start():
    result = chunk("abcdefgh", offset=3)
    assert result.content == "defgh"
    assert result.has_more is False


def test_cap_smaller_than_window_truncates_and_marks():
    result = chunk("abcdefghij", max_bytes=4)
    assert result.content == f"abcd\n{TRUNCATION_MARKER}"
    assert result.truncated is True
    assert result.next_offset == 4
    assert result.has_more is True


def test_offset_plus_cap_compose():
    result = chunk("abcdefghij", offset=2, max_bytes=3)
    assert result.content == f"cde\n{TRUNCATION_MARKER}"
    assert result.next_offset == 5
    assert result.has_more is True


def test_cap_larger_than_window_does_not_truncate():
    result = chunk("abc", max_bytes=100)
    assert result.content == "abc"
    assert result.truncated is False


def test_offset_at_end_yields_empty_window():
    result = chunk("abc", offset=3)
    assert result.content == ""
    assert result.has_more is False


def test_offset_past_end_yields_empty_window():
    result = chunk("abc", offset=99)
    assert result.content == ""


def test_negative_offset_is_clamped_to_zero():
    result = chunk("abc", offset=-5)
    assert result.content == "abc"


def test_marker_is_the_exact_contract_string():
    assert TRUNCATION_MARKER == (
        "*OUTPUT TRUNCATED PLS INCREASE THE CAP OR DO CHUNKED REQUEST*"
    )


def test_multibyte_truncation_does_not_crash():
    # Cap in the middle of a multibyte char; decode must drop the partial byte.
    result = chunk("café" * 10, max_bytes=5)
    assert result.truncated is True
    assert TRUNCATION_MARKER in result.content
