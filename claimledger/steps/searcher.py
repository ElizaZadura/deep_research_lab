"""
Searcher: executes the plan, collects sources with REAL urls.

No synthesis happens here. Each query goes through the backend's web_search
(the Responses API web_search tool), and every url citation the model
grounded its answer on becomes a Source - classified by code, deduplicated
by url, with EXCLUDED-tier sources (social media) dropped.
"""

from concurrent.futures import ThreadPoolExecutor

from ..llm import LLMBackend
from ..models import Source, SourceTier, SearchPlan
from ..sources import extract_domain, infer_publisher_type, infer_tier


def execute_plan(backend: LLMBackend, plan: SearchPlan, max_workers: int = 4) -> list[Source]:
    queries = [sq.query for sq in plan.searches]
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        outcomes = list(pool.map(backend.web_search, queries))

    sources: list[Source] = []
    seen_urls: set[str] = set()
    excluded = 0
    for query, outcome in zip(queries, outcomes):
        for citation in outcome.citations:
            if citation.url in seen_urls:
                continue
            seen_urls.add(citation.url)
            tier = infer_tier(citation.url)
            if tier is SourceTier.EXCLUDED:
                excluded += 1
                continue
            sources.append(
                Source(
                    id=f"S{len(sources) + 1}",
                    url=citation.url,
                    title=citation.title,
                    domain=extract_domain(citation.url),
                    publisher_type=infer_publisher_type(citation.url),
                    tier=tier,
                    snippet=outcome.text,
                    query=query,
                )
            )
    if excluded:
        print(f"  (dropped {excluded} excluded-tier source(s))")
    return sources
