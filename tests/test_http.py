"""The shared HTTP client factory must apply the agreed UA/timeout/redirect policy."""

from web_search_tool.core.http import USER_AGENT, build_client


def test_client_has_browser_user_agent():
    with build_client() as client:
        assert client.headers["User-Agent"] == USER_AGENT
        assert "Mozilla" in client.headers["User-Agent"]


def test_client_follows_redirects():
    with build_client() as client:
        assert client.follow_redirects is True


def test_client_timeout_is_configurable():
    with build_client(timeout=5) as client:
        assert client.timeout.connect == 5
        assert client.timeout.read == 5
