"""Tavily adapter. Tavily returns plain dicts and carries a relevance score.

The normalizer is pure over the response dict; the provider lazily imports the
SDK so unit tests never depend on it being installed or on a key being present.
"""

from __future__ import annotations

import base64
from typing import TYPE_CHECKING, Any

from web_search_tool.core.errors import ProviderError, UsageError
from web_search_tool.core.models import (
    ResearchSource,
    ResearchTask,
    SearchResponse,
    SearchResult,
    Vertical,
)
from web_search_tool.core.monitoring import span

if TYPE_CHECKING:
    from pathlib import Path

    from web_search_tool.core.capabilities import ProviderSpec
    from web_search_tool.core.models import SearchRequest

PROVIDER_NAME = "tavily"

# Tavily research file-attachment limits (per the /research API).
_RESEARCH_FILE_EXTS = frozenset({".txt", ".md", ".json"})
_MAX_RESEARCH_FILES = 5


def build_file_attachments(paths: list[Path]) -> list[dict[str, str]]:
    """Encode local files into Tavily research ``files`` entries (base64).

    Each entry is ``{name, data, type: "base64"}``. Raises :class:`UsageError`
    for too many files or an unsupported extension (.txt/.md/.json only).
    """
    if len(paths) > _MAX_RESEARCH_FILES:
        msg = f"At most {_MAX_RESEARCH_FILES} files may be attached; got {len(paths)}."
        raise UsageError(msg)
    attachments: list[dict[str, str]] = []
    for path in paths:
        if path.suffix.lower() not in _RESEARCH_FILE_EXTS:
            allowed = ", ".join(sorted(_RESEARCH_FILE_EXTS))
            msg = f"Unsupported attachment {path.name!r}; allowed types: {allowed}."
            raise UsageError(msg)
        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
        attachments.append({"name": path.name, "data": encoded, "type": "base64"})
    return attachments


def normalize_tavily(raw: dict[str, Any], query: str) -> SearchResponse:
    """Tavily ``results`` dicts → :class:`SearchResult` with score populated."""
    results: list[SearchResult] = []
    for row in raw.get("results", []):
        score = row.get("score")
        results.append(
            SearchResult(
                title=str(row.get("title", "")),
                url=str(row.get("url", "")),
                snippet=str(row.get("content")) if row.get("content") else None,
                score=float(score) if isinstance(score, (int, float)) else None,
            )
        )
    return SearchResponse(
        vertical=Vertical.SEARCH, provider=PROVIDER_NAME, query=query, results=results
    )


class TavilySearchProvider:
    name = PROVIDER_NAME

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key

    def search(self, req: SearchRequest, spec: ProviderSpec) -> SearchResponse:
        try:
            from tavily import (
                TavilyClient,  # noqa: PLC0415 (deferred; SDK optional for unit tests)
            )
        except ImportError as e:  # pragma: no cover - exercised only without the SDK
            msg = "The 'tavily-python' package is required for Tavily search."
            raise ProviderError(msg) from e
        try:
            with span("provider.search", PROVIDER_NAME, provider=PROVIDER_NAME) as s:
                client = TavilyClient(api_key=self._api_key)
                raw = dict(client.search(req.query, max_results=req.limit))
                if s is not None:
                    s.set_data("n_results", len(raw.get("results", [])))
        except Exception as e:  # noqa: BLE001 (SDK raises a variety of error types)
            msg = f"Tavily request failed: {e}"
            raise ProviderError(msg) from e
        return normalize_tavily(raw, req.query)


def normalize_research(
    raw: dict[str, Any], request_id: str, *, model: str | None = None
) -> ResearchTask:
    """Tavily research dict → :class:`ResearchTask` with numbered sources."""
    sources = [
        ResearchSource(n=i, title=s.get("title"), url=str(s.get("url", "")))
        for i, s in enumerate(raw.get("sources", []), start=1)
        if isinstance(s, dict)
    ]
    return ResearchTask(
        request_id=str(raw.get("request_id") or request_id),
        status=str(raw.get("status", "unknown")),
        model=model,
        content=raw.get("content"),
        sources=sources,
    )


class TavilyResearchClient:
    """Launches and polls Tavily's async deep-research tasks."""

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key

    def launch(
        self,
        query: str,
        *,
        model: str,
        files: list[dict[str, str]] | None = None,
    ) -> ResearchTask:
        client = self._client()
        kwargs: dict[str, Any] = {
            "input": query,
            "model": model,
            "citation_format": "numbered",
        }
        if files:
            # Forwarded into the /research payload by the SDK's **kwargs.
            kwargs["files"] = files
        try:
            with span("research.launch", model, model=model) as s:
                raw = dict(client.research(**kwargs))
                if s is not None:
                    s.set_data("status", str(raw.get("status", "unknown")))
        except Exception as e:  # noqa: BLE001 (SDK raises a variety of error types)
            msg = f"Tavily research launch failed: {e}"
            raise ProviderError(msg) from e
        return normalize_research(raw, "", model=model)

    def status(self, request_id: str) -> ResearchTask:
        client = self._client()
        try:
            with span("research.poll", request_id) as s:
                raw = dict(client.get_research(request_id))
                if s is not None:
                    s.set_data("status", str(raw.get("status", "unknown")))
        except Exception as e:  # noqa: BLE001 (SDK raises a variety of error types)
            msg = f"Tavily research status failed: {e}"
            raise ProviderError(msg) from e
        return normalize_research(raw, request_id)

    def _client(self) -> Any:
        try:
            from tavily import (
                TavilyClient,  # noqa: PLC0415 (deferred; SDK optional for unit tests)
            )
        except ImportError as e:  # pragma: no cover - exercised only without the SDK
            msg = "The 'tavily-python' package is required for Tavily research."
            raise ProviderError(msg) from e
        return TavilyClient(api_key=self._api_key)
