"""Normalized output schema — the caller-facing contract.

Heterogeneous provider/vertical shapes are normalized at the adapter boundary
onto a common :class:`SearchResult` base plus per-vertical subtypes, then wrapped
in an :class:`Envelope` so humans, scripts, and agents read one stable shape.

Subtype fields must survive JSON serialization even though ``results`` is typed
as the base class, so the list uses :class:`~pydantic.SerializeAsAny` — otherwise
pydantic would serialize by the declared base type and drop vertical fields.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, SerializeAsAny


class Vertical(StrEnum):
    """The search surfaces the CLI exposes; ``SEARCH`` is generic multi-provider."""

    SEARCH = "search"
    NEWS = "news"
    JOBS = "jobs"
    SCHOLAR = "scholar"
    IMAGES = "images"
    VIDEOS = "videos"
    REVERSE_IMAGE = "reverse-image"


class ScholarSort(StrEnum):
    """Sort key for scholar results; date is native, cites is client-side."""

    RELEVANCE = "relevance"
    DATE = "date"
    CITES = "cites"


class SearchRequest(BaseModel):
    """A single resolved search invocation passed from the CLI into the engine.

    ``query`` holds an image URL for the reverse-image vertical; ``location`` is
    the geographic filter for jobs; ``provider`` overrides the default only for
    generic :attr:`Vertical.SEARCH`. The ``min_cites``/``author``/``year_from``/
    ``year_to`` filters apply only to the scholar vertical.
    """

    vertical: Vertical
    query: str
    limit: int = 10
    location: str | None = None
    provider: str | None = None
    min_cites: int | None = None
    author: str | None = None
    year_from: int | None = None
    year_to: int | None = None
    sort: ScholarSort | None = None


class SearchResult(BaseModel):
    """One normalized hit. ``score`` is None when the provider omits relevance."""

    title: str
    url: str
    snippet: str | None = None
    score: float | None = None


class JobResult(SearchResult):
    company: str | None = None
    location: str | None = None
    via: str | None = None
    posted_at: str | None = None
    schedule_type: str | None = None
    apply_options: list[dict[str, Any]] = Field(default_factory=list)
    description: str | None = None


class NewsResult(SearchResult):
    source: str | None = None
    date: str | None = None
    thumbnail: str | None = None


class ScholarResult(SearchResult):
    authors: list[str] = Field(default_factory=list)
    publication: str | None = None
    year: int | None = None
    cited_by: int | None = None
    pdf_link: str | None = None


class MediaResult(SearchResult):
    """Shared shape for the image, video, and reverse-image verticals."""

    thumbnail: str | None = None
    source: str | None = None
    duration: str | None = None


class SearchResponse(BaseModel):
    """Normalized results for one vertical plus optional SerpAPI rich blocks."""

    vertical: Vertical
    provider: str
    query: str
    results: list[SerializeAsAny[SearchResult]] = Field(default_factory=list)
    answer_box: dict[str, Any] | None = None
    knowledge_graph: dict[str, Any] | None = None


ESCALATION_MESSAGE = "Fetch chain completely failed, try using agent-browser"


class FetchAttempt(BaseModel):
    """One converter's outcome; soft failures carry ok=False, never an exception."""

    fetcher: str
    ok: bool
    text: str | None = None
    failure_reason: str | None = None  # "short_content"|"http_403"|"unsupported"|...


class EscalationSignal(BaseModel):
    """Emitted when every converter in the cascade fails for a URL."""

    url: str
    message: str = ESCALATION_MESSAGE


class FetchResult(BaseModel):
    """The winning content for a URL plus the full fall-through trace and paging."""

    url: str
    ok: bool
    content: str | None = None
    winner: str | None = None
    attempts: list[FetchAttempt] = Field(default_factory=list)
    escalation: EscalationSignal | None = None
    truncated: bool = False
    next_offset: int | None = None
    has_more: bool = False


class CompareResult(BaseModel):
    """Every converter's labeled attempt for one URL, including failures."""

    url: str
    attempts: list[FetchAttempt] = Field(default_factory=list)


class ResearchSource(BaseModel):
    """One numbered citation in a research report."""

    n: int
    title: str | None = None
    url: str


class ResearchTask(BaseModel):
    """An async Tavily research task; content/sources populate on completion."""

    request_id: str
    status: str  # "queued" | "running" | "completed" | "failed" | "error"
    model: str | None = None
    content: str | None = None  # cited markdown on completion
    sources: list[ResearchSource] = Field(default_factory=list)


class Envelope(BaseModel):
    """Uniform command output wrapper with paging and error metadata."""

    command: str
    ok: bool
    data: Any = None
    truncated: bool = False
    next_offset: int | None = None
    has_more: bool = False
    error: dict[str, Any] | None = None
