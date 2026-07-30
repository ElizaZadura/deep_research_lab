"""Execute phased searches and preserve citation-local provenance."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from ..llm import LLMBackend
from ..models import SearchQuery, Source, SourceTier
from ..sources import extract_domain, infer_publisher_type, infer_tier


def canonical_url(url: str) -> str:
    """Normalize tracking parameters without collapsing materially distinct pages."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return url
    query = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if not key.lower().startswith("utm_")
    ]
    return urlunsplit(
        (parts.scheme.lower(), parts.netloc.lower(), parts.path, urlencode(query), "")
    )


def execute_queries(
    backend: LLMBackend,
    queries: list[SearchQuery],
    *,
    as_of_date: date,
    retrieved_at: datetime,
    existing_urls: set[str] | None = None,
    start_index: int = 1,
    max_workers: int = 4,
) -> tuple[list[Source], list[dict]]:
    if not queries:
        return [], []

    def run(query: SearchQuery):
        return backend.web_search(
            query.query,
            as_of_date=as_of_date,
            search_intent=f"{query.phase}: {query.reason}",
        )

    with ThreadPoolExecutor(max_workers=min(max_workers, len(queries))) as pool:
        outcomes = list(pool.map(run, queries))

    sources: list[Source] = []
    seen_urls = set(existing_urls or ())
    traces: list[dict] = []
    excluded = 0
    for search_query, outcome in zip(queries, outcomes):
        cited_urls: list[str] = []
        for citation in outcome.citations:
            normalized_url = canonical_url(citation.url)
            cited_urls.append(normalized_url)
            if normalized_url in seen_urls:
                continue
            seen_urls.add(normalized_url)
            tier = infer_tier(normalized_url)
            if tier is SourceTier.EXCLUDED:
                excluded += 1
                continue
            # The whole search answer may mix several citations. Only use the
            # citation-local block as evidence. A whole-answer fallback is safe
            # solely when the answer cited exactly one source.
            snippet = citation.evidence.strip()
            if not snippet and len(outcome.citations) == 1:
                snippet = outcome.text.strip()
            if not snippet:
                snippet = "No citation-local evidence span was returned."
            sources.append(
                Source(
                    id=f"S{start_index + len(sources)}",
                    url=normalized_url,
                    title=citation.title,
                    domain=extract_domain(normalized_url),
                    publisher_type=infer_publisher_type(normalized_url),
                    tier=tier,
                    snippet=snippet,
                    query=search_query.query,
                    search_phase=search_query.phase,
                    retrieved_at=retrieved_at,
                )
            )
        traces.append(
            {
                "query": search_query.query,
                "reason": search_query.reason,
                "phase": search_query.phase,
                "temporal_role": search_query.temporal_role,
                "cited_urls": cited_urls,
                "consulted_urls": [canonical_url(url) for url in outcome.consulted_urls],
            }
        )
    if excluded:
        print(f"  (dropped {excluded} excluded-tier source(s))")
    return sources, traces
