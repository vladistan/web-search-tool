"""SerpAPI adapter — one engine-specific normalizer per vertical.

Every normalizer is a pure function over a captured response dict so it can be
unit-tested against golden fixtures with no network. The live provider lazily
imports the SerpAPI SDK, builds per-engine request params (the reverse-image and
jobs quirks), dispatches to the matching normalizer, and attaches the optional
``answer_box``/``knowledge_graph`` rich blocks.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from web_search_tool.core.errors import ProviderError, UsageError
from web_search_tool.core.models import (
    JobResult,
    MediaResult,
    NewsResult,
    ScholarResult,
    ScholarSort,
    SearchResponse,
    SearchResult,
    Vertical,
)
from web_search_tool.core.monitoring import span

if TYPE_CHECKING:
    from collections.abc import Callable

    from web_search_tool.core.capabilities import ProviderSpec
    from web_search_tool.core.models import SearchRequest

PROVIDER_NAME = "serpapi"

# Locations SerpAPI google_jobs rejects; jobs filtering must be geographic.
_NON_GEOGRAPHIC_LOCATIONS = frozenset(
    {"remote", "anywhere", "worldwide", "work from home", "wfh", "global"}
)

# Scholar has no native min-citations param, so fetch this many then filter.
_SCHOLAR_FILTER_POOL = 20
_YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")


def _s(value: Any) -> str:
    """Coerce a possibly-missing field to a string ("" for None)."""
    return "" if value is None else str(value)


def _extract_year(summary: str | None) -> int | None:
    """Pull the first 4-digit publication year out of a scholar summary line."""
    if not summary:
        return None
    match = _YEAR_RE.search(summary)
    return int(match.group(0)) if match else None


def normalize_search(raw: dict[str, Any], query: str) -> SearchResponse:
    """Generic SerpAPI google results (``organic_results``); no relevance score."""
    results: list[SearchResult] = [
        SearchResult(
            title=_s(row.get("title")),
            url=_s(row.get("link")),
            snippet=_s(row.get("snippet")) or None,
            score=None,
        )
        for row in raw.get("organic_results", [])
    ]
    return SearchResponse(
        vertical=Vertical.SEARCH,
        provider=PROVIDER_NAME,
        query=query,
        results=results,
        answer_box=raw.get("answer_box"),
        knowledge_graph=raw.get("knowledge_graph"),
    )


def normalize_news(raw: dict[str, Any], query: str) -> SearchResponse:
    """SerpAPI ``google_news`` → :class:`NewsResult` (source/date/thumbnail)."""
    results: list[SearchResult] = []
    for row in raw.get("news_results", []):
        source = row.get("source")
        source_name = source.get("name") if isinstance(source, dict) else source
        results.append(
            NewsResult(
                title=_s(row.get("title")),
                url=_s(row.get("link")),
                snippet=_s(row.get("snippet")) or None,
                source=_s(source_name) or None,
                date=_s(row.get("iso_date") or row.get("date")) or None,
                thumbnail=_s(row.get("thumbnail")) or None,
            )
        )
    return SearchResponse(
        vertical=Vertical.NEWS, provider=PROVIDER_NAME, query=query, results=results
    )


def normalize_scholar(raw: dict[str, Any], query: str) -> SearchResponse:
    """SerpAPI ``google_scholar`` (``organic_results``) → :class:`ScholarResult`."""
    results: list[SearchResult] = []
    for row in raw.get("organic_results", []):
        pub_info = row.get("publication_info")
        pub_info = pub_info if isinstance(pub_info, dict) else {}
        authors = [
            _s(a.get("name"))
            for a in pub_info.get("authors", [])
            if isinstance(a, dict) and a.get("name")
        ]
        cited_by = None
        inline = row.get("inline_links")
        if isinstance(inline, dict) and isinstance(inline.get("cited_by"), dict):
            total = inline["cited_by"].get("total")
            cited_by = int(total) if isinstance(total, int) else None
        pdf_link = None
        for res in row.get("resources", []):
            if isinstance(res, dict) and res.get("file_format") == "PDF":
                pdf_link = _s(res.get("link")) or None
                break
        summary = _s(pub_info.get("summary")) or None
        results.append(
            ScholarResult(
                title=_s(row.get("title")),
                url=_s(row.get("link")),
                snippet=_s(row.get("snippet")) or None,
                authors=authors,
                publication=summary,
                year=_extract_year(summary),
                cited_by=cited_by,
                pdf_link=pdf_link,
            )
        )
    return SearchResponse(
        vertical=Vertical.SCHOLAR, provider=PROVIDER_NAME, query=query, results=results
    )


def normalize_jobs(raw: dict[str, Any], query: str) -> SearchResponse:
    """SerpAPI ``google_jobs`` → :class:`JobResult` (company/location/via/apply)."""
    results: list[SearchResult] = []
    for row in raw.get("jobs_results", []):
        apply_options = [o for o in row.get("apply_options", []) if isinstance(o, dict)]
        url = _s(apply_options[0].get("link")) if apply_options else ""
        detected = row.get("detected_extensions")
        detected = detected if isinstance(detected, dict) else {}
        results.append(
            JobResult(
                title=_s(row.get("title")),
                url=url,
                snippet=_s(row.get("description")) or None,
                company=_s(row.get("company_name")) or None,
                location=_s(row.get("location")) or None,
                via=_s(row.get("via")) or None,
                posted_at=_s(detected.get("posted_at")) or None,
                schedule_type=_s(detected.get("schedule_type")) or None,
                apply_options=apply_options,
                description=_s(row.get("description")) or None,
            )
        )
    return SearchResponse(
        vertical=Vertical.JOBS, provider=PROVIDER_NAME, query=query, results=results
    )


def normalize_images(raw: dict[str, Any], query: str) -> SearchResponse:
    """SerpAPI ``google_images`` (``images_results``) → :class:`MediaResult`."""
    results: list[SearchResult] = [
        MediaResult(
            title=_s(row.get("title")),
            url=_s(row.get("original") or row.get("link")),
            thumbnail=_s(row.get("thumbnail")) or None,
            source=_s(row.get("source")) or None,
        )
        for row in raw.get("images_results", [])
    ]
    return SearchResponse(
        vertical=Vertical.IMAGES, provider=PROVIDER_NAME, query=query, results=results
    )


def normalize_videos(raw: dict[str, Any], query: str) -> SearchResponse:
    """SerpAPI ``google_videos`` (``video_results``) → :class:`MediaResult`."""
    results: list[SearchResult] = []
    for row in raw.get("video_results", []):
        channel = row.get("channel")
        channel_name = channel.get("name") if isinstance(channel, dict) else channel
        source = channel_name or row.get("source") or row.get("displayed_link")
        results.append(
            MediaResult(
                title=_s(row.get("title")),
                url=_s(row.get("link")),
                thumbnail=_s(row.get("thumbnail")) or None,
                source=_s(source) or None,
                duration=_s(row.get("duration") or row.get("length")) or None,
            )
        )
    return SearchResponse(
        vertical=Vertical.VIDEOS, provider=PROVIDER_NAME, query=query, results=results
    )


def normalize_reverse_image(raw: dict[str, Any], query: str) -> SearchResponse:
    """SerpAPI ``google_reverse_image`` (``image_results``) → :class:`MediaResult`."""
    results: list[SearchResult] = [
        MediaResult(
            title=_s(row.get("title")),
            url=_s(row.get("link")),
            thumbnail=_s(row.get("thumbnail") or row.get("original_image")) or None,
            source=_s(row.get("source")) or None,
        )
        for row in raw.get("image_results", [])
    ]
    return SearchResponse(
        vertical=Vertical.REVERSE_IMAGE,
        provider=PROVIDER_NAME,
        query=query,
        results=results,
    )


# Engine string → pure normalizer. The capability map binds verticals to engines.
_NORMALIZERS: dict[str, Callable[[dict[str, Any], str], SearchResponse]] = {
    "google": normalize_search,
    "google_news": normalize_news,
    "google_scholar": normalize_scholar,
    "google_jobs": normalize_jobs,
    "google_images": normalize_images,
    "google_videos": normalize_videos,
    "google_reverse_image": normalize_reverse_image,
}

# Engines that accept a ``num`` result-count hint.
_NUM_AWARE_ENGINES = frozenset(
    {"google", "google_news", "google_scholar", "google_images", "google_videos"}
)


def _validate_jobs_location(location: str | None) -> None:
    if location and location.strip().lower() in _NON_GEOGRAPHIC_LOCATIONS:
        msg = (
            f"google_jobs requires a geographic --location; {location!r} is not one. "
            f"Put work-style terms (e.g. 'remote') in the query instead."
        )
        raise UsageError(msg)


def _build_params(engine: str, req: SearchRequest) -> dict[str, Any]:
    """Build the per-engine request params, applying the reverse-image/jobs quirks."""
    if engine == "google_reverse_image":
        # The query carries the image URL; reverse image uses image_url, not q.
        return {"image_url": req.query}
    params: dict[str, Any] = {"q": req.query}
    if engine == "google_jobs":
        _validate_jobs_location(req.location)
        if req.location:
            params["location"] = req.location
    if engine == "google_scholar":
        if req.author:
            # Scholar's native author: operator scopes the query server-side.
            params["q"] = f'{req.query} author:"{req.author}"'
        if req.year_from is not None:
            params["as_ylo"] = req.year_from
        if req.year_to is not None:
            params["as_yhi"] = req.year_to
        if req.sort is ScholarSort.DATE:
            params["scisbd"] = 2  # native: sort by date (most recent first)
    if engine in _NUM_AWARE_ENGINES:
        params["num"] = req.limit
    if engine == "google_scholar" and _needs_scholar_pool(req):
        # min-cites and cites-sort have no native param; over-fetch then post-process.
        params["num"] = max(req.limit, _SCHOLAR_FILTER_POOL)
    return params


def _needs_scholar_pool(req: SearchRequest) -> bool:
    return req.min_cites is not None or req.sort is ScholarSort.CITES


class SerpApiSearchProvider:
    """Live SerpAPI provider; dispatches per-engine via the capability map."""

    name = PROVIDER_NAME

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key

    def search(self, req: SearchRequest, spec: ProviderSpec) -> SearchResponse:
        engine = spec.engine or "google"
        normalizer = _NORMALIZERS.get(engine)
        if normalizer is None:
            msg = f"No SerpAPI normalizer for engine {engine!r}"
            raise UsageError(msg)
        params = _build_params(engine, req)
        raw = self._call(engine, params)
        response = normalizer(raw, req.query)
        if engine == "google_scholar":
            if req.min_cites is not None:
                response.results = [
                    r
                    for r in response.results
                    if isinstance(r, ScholarResult)
                    and (r.cited_by or 0) >= req.min_cites
                ]
            if req.sort is ScholarSort.CITES:
                response.results.sort(
                    key=lambda r: getattr(r, "cited_by", 0) or 0, reverse=True
                )
        return response

    def _call(self, engine: str, params: dict[str, Any]) -> dict[str, Any]:
        try:
            from serpapi import (
                Client,  # noqa: PLC0415 (deferred; SDK optional for unit tests)
            )
        except ImportError as e:  # pragma: no cover - exercised only without the SDK
            msg = "The 'serpapi' package is required for live SerpAPI search."
            raise ProviderError(msg) from e
        try:
            with span(
                "provider.search", PROVIDER_NAME, provider=PROVIDER_NAME, engine=engine
            ):
                client = Client(api_key=self._api_key)
                raw = client.search(engine=engine, **params)
                return dict(raw)
        except UsageError:
            raise
        except Exception as e:  # noqa: BLE001 (SDK raises a variety of error types)
            msg = f"SerpAPI request failed: {e}"
            raise ProviderError(msg) from e
