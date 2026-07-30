"""Source-date enrichment and a bounded temporal coverage audit."""

from datetime import date

from ..llm import LLMBackend
from ..models import (
    FreshnessAudit,
    SearchQuery,
    Source,
    SourceMetadataResult,
    TemporalEvidenceReview,
    TemporalScope,
)

METADATA_INSTRUCTIONS = """Role: conservative source-date recorder.

Goal: record only dates and current-status evidence explicitly visible in each
source's title, URL, or citation-local material.

Rules:
- Return one record for every source id, in the same order.
- Never infer a publication/update date from general knowledge.
- published_at is the source's publication/release date when explicit.
- updated_at is the last-updated/revision date when explicit.
- date_basis is source_explicit for a date stated as source metadata,
  search_summary for a date stated in the cited material, url_inferred only
  when the URL itself unambiguously encodes the full date, otherwise unknown.
- A date describing an event inside an article is not necessarily the article's
  publication date. Leave dates null if that distinction is unclear.
- supports_current_status is true only when the cited material directly
  establishes a catalog, availability, status, incumbent, rule, price, release,
  deprecation, or equivalent state current at retrieval time.
- The inclusive research cutoff is {as_of_date}; reject dates after it."""


AUDIT_INSTRUCTIONS = """Role: temporal evidence labeler.

Goal: identify which supplied sources establish current authority, landscape,
and supersession evidence as of {as_of_date}. Code—not you—computes coverage.

Rules:
- Return only supplied source ids.
- authoritative_current_source_ids: official catalogs, documentation,
  registries, filings, government pages, or other sources authoritative for the
  entity's current state. An official product vendor is authoritative for its
  own catalog, availability, documented features, and deprecations, though not
  automatically for superiority or outcome claims.
- current_landscape_source_ids: sources directly establishing the currently
  available lineup, incumbent, rule, status, price, or equivalent.
- supersession_source_ids: sources directly documenting recent changes,
  releases, amendments, replacement, deprecation, or supersession. A live
  release/deprecation index qualifies even when no change occurred on the
  cutoff date.
- A current undated official catalog can establish present status because it
  was retrieved at the cutoff, but it does not establish a historical date.
- Do not evaluate whether task-specific benchmarks, user studies, pricing
  comparisons, or ideal application evidence exist. Those are research gaps,
  never temporal gaps.
- Do not return a coverage status, missing checks, or follow-up queries."""


def enrich_source_dates(
    backend: LLMBackend,
    sources: list[Source],
    *,
    as_of_date: date,
) -> SourceMetadataResult:
    blocks = []
    for source in sources:
        blocks.append(
            f"[{source.id}] {source.title}\n"
            f"url: {source.url}\n"
            f"retrieved_at: {source.retrieved_at}\n"
            f"material: {source.snippet}"
        )
    result = backend.structured(
        METADATA_INSTRUCTIONS.format(as_of_date=as_of_date.isoformat()),
        "Sources:\n\n" + "\n\n---\n\n".join(blocks),
        SourceMetadataResult,
    )
    by_id = {item.source_id.strip().upper(): item for item in result.sources}
    valid_ids = {source.id for source in sources}
    normalized = []
    for source in sources:
        item = by_id.get(source.id)
        if item is None:
            continue
        item.source_id = source.id
        if item.published_at and item.published_at > as_of_date:
            item.published_at = None
        if item.updated_at and item.updated_at > as_of_date:
            item.updated_at = None
        if (
            item.published_at
            and item.updated_at
            and item.updated_at < item.published_at
        ):
            item.updated_at = None
        source.published_at = item.published_at
        source.updated_at = item.updated_at
        source.date_basis = item.date_basis
        source.supports_current_status = item.supports_current_status
        if item.source_id in valid_ids:
            normalized.append(item)
    result.sources = normalized
    return result


def audit_freshness(
    backend: LLMBackend,
    brief_text: str,
    temporal_scope: TemporalScope,
    sources: list[Source],
    completed_queries: list[SearchQuery],
    *,
    max_follow_up_queries: int = 2,
) -> FreshnessAudit:
    blocks = []
    for source in sources:
        explicit_date = source.updated_at or source.published_at
        blocks.append(
            f"[{source.id}] {source.title}\n"
            f"url: {source.url}\n"
            f"publisher: {source.publisher_type.value} | tier: {source.tier.value}\n"
            f"published_at: {source.published_at} | updated_at: {source.updated_at}\n"
            f"retrieved_at: {source.retrieved_at} | date_basis: {source.date_basis}\n"
            f"supports_current_status: {source.supports_current_status}\n"
            f"latest_explicit_date: {explicit_date}\n"
            f"material: {source.snippet}"
        )
    query_lines = "\n".join(
        f"- [{query.phase}] {query.query} — {query.reason}"
        for query in completed_queries
    )
    input_text = (
        f"Research brief:\n{brief_text}\n\n"
        f"Temporal scope:\n{temporal_scope.model_dump_json(indent=2)}\n\n"
        f"Completed searches:\n{query_lines or '- none'}\n\n"
        f"Collected sources:\n\n" + "\n\n---\n\n".join(blocks)
    )
    review = backend.structured(
        AUDIT_INSTRUCTIONS.format(
            as_of_date=temporal_scope.as_of_date.isoformat()
        ),
        input_text,
        TemporalEvidenceReview,
    )

    valid_ids = {source.id for source in sources}
    current_status_ids = {
        source.id for source in sources if source.supports_current_status
    }
    authoritative_ids = list(dict.fromkeys(
        sid.strip().upper()
        for sid in review.authoritative_current_source_ids
        if sid.strip().upper() in valid_ids
        and (
            not temporal_scope.requires_current_verification
            or sid.strip().upper() in current_status_ids
        )
    ))
    landscape_ids = list(dict.fromkeys(
        sid.strip().upper()
        for sid in review.current_landscape_source_ids
        if sid.strip().upper() in valid_ids
        and sid.strip().upper() in current_status_ids
    ))
    supersession_ids = list(dict.fromkeys(
        sid.strip().upper()
        for sid in review.supersession_source_ids
        if sid.strip().upper() in valid_ids
    ))
    explicit_dates = [
        item
        for source in sources
        for item in (source.published_at, source.updated_at)
        if item is not None and item <= temporal_scope.as_of_date
    ]
    latest_explicit_date = max(explicit_dates) if explicit_dates else None

    completed_roles = {query.temporal_role for query in completed_queries}
    gaps: list[str] = []
    if temporal_scope.requires_current_verification:
        if "current_landscape" not in completed_roles:
            gaps.append("No explicit current-landscape search was completed.")
        if "recent_changes" not in completed_roles:
            gaps.append("No explicit recent-change or supersession search was completed.")
        if not authoritative_ids:
            gaps.append("No authoritative current-state source was identified.")
        if not landscape_ids:
            gaps.append("No cited source directly established the current landscape.")
        # A completed recent-change search plus a live authoritative landscape
        # is sufficient even when there was no discrete supersession to cite.
        if "recent_changes" in completed_roles and not supersession_ids and not landscape_ids:
            gaps.append("The recent-change search produced no defensible status evidence.")
    else:
        if "current_landscape" not in completed_roles and not sources:
            gaps.append("No discovery evidence was collected through the cutoff.")

    verified = not gaps
    current_state_verified = (
        not temporal_scope.requires_current_verification
        or (bool(authoritative_ids) and bool(landscape_ids))
    )
    if verified:
        status = "verified"
    elif current_state_verified or bool(authoritative_ids) or bool(landscape_ids):
        status = "partial"
    else:
        status = "unverified"

    follow_up_searches: list[SearchQuery] = []
    topic = next(
        (
            line.removeprefix("- Topic:").strip()
            for line in brief_text.splitlines()
            if line.startswith("- Topic:")
        ),
        brief_text.splitlines()[0] if brief_text.splitlines() else "research topic",
    )
    if not verified and max_follow_up_queries > 0:
        if (
            "current_landscape" not in completed_roles
            or not authoritative_ids
            or not landscape_ids
        ):
            follow_up_searches.append(
                SearchQuery(
                    query=(
                        f"{topic} current official catalog status "
                        f"{temporal_scope.as_of_date.year}"
                    ),
                    reason="Establish the authoritative current landscape at the cutoff.",
                    phase="freshness_followup",
                    temporal_role="current_landscape",
                )
            )
        if "recent_changes" not in completed_roles:
            follow_up_searches.append(
                SearchQuery(
                    query=(
                        f"{topic} latest releases changes deprecations replacements "
                        f"{temporal_scope.as_of_date.year} official"
                    ),
                    reason="Check for recent changes and superseding state through the cutoff.",
                    phase="freshness_followup",
                    temporal_role="recent_changes",
                )
            )

    result = FreshnessAudit(
        as_of_date=temporal_scope.as_of_date,
        status=status,
        current_state_verified=current_state_verified,
        authoritative_current_source_ids=authoritative_ids,
        latest_explicit_source_date=latest_explicit_date,
        coverage_through=(
            temporal_scope.as_of_date if verified else latest_explicit_date
        ),
        rationale=review.note,
        unresolved_temporal_gaps=gaps,
        follow_up_searches=follow_up_searches[:max_follow_up_queries],
    )
    return result
