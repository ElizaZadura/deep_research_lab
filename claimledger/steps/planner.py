"""Two-pass planner: current-landscape discovery, then targeted evidence search."""

from datetime import date

from ..llm import LLMBackend
from ..models import (
    DiscoveryPlan,
    ResearchBrief,
    SearchPlan,
    SearchQuery,
    Source,
    TemporalScope,
)

DISCOVERY_INSTRUCTIONS = """Role: research freshness planner.

Goal: classify the topic's temporal sensitivity and plan a version-agnostic
first pass that establishes the current landscape as of {as_of_date}.

Success criteria:
- The as_of_date in temporal_scope is exactly {as_of_date}.
- Use stable for topics whose answer rarely changes, evolving for topics that
  change over months/years, and rapid for products, AI models, software,
  prices, laws, office holders, active events, or other frequently changing state.
- requires_current_verification is true whenever a present-tense recommendation
  could become wrong because the underlying landscape changed.
- For rapid topics, normally use a 120-day freshness window; for evolving
  topics normally use 365 days. Adjust only when the domain clearly requires it.
- Plan 1 to {max_discovery_queries} short discovery queries. They must discover
  the current landscape without naming versions, releases, people, or products
  recalled from model memory unless the user explicitly named them.
- At least one query must seek an authoritative current catalog, status page,
  release index, official documentation, registry, or equivalent.
- Queries must include the as-of year or an unambiguous latest/current term
  where useful, but must not exclude evergreen authoritative pages.
- Every query phase is discovery.
- Set temporal_role=current_landscape for the authoritative catalog/status
  query. When current verification is required, include a separate query with
  temporal_role=recent_changes that checks releases, amendments, deprecations,
  replacements, or supersessions through the cutoff.
- success_criteria must state what current-state facts need verification.

Constraints:
- Coverage ending at the as-of date is not the same as using only recent
  sources. Older primary evidence may remain important.
- Do not assume that an older named version is still current.
- Do not claim that search can prove exhaustive coverage."""


EVIDENCE_INSTRUCTIONS = """Role: evidence search planner.

Goal: use the live discovery material to plan targeted research for the locked
brief, with evidence coverage through {as_of_date}.

Success criteria:
- Plan between 1 and {max_queries} evidence queries, most important first.
- Ground current names, versions, and entities in the discovery material. Do
  not introduce a supposedly current entity from model memory.
- Include primary or authoritative sources that settle the question.
- Include independent evidence where it can test vendor/official claims.
- Deliberately surface the strongest questionable claims so they can be
  evaluated rather than ignored.
- For rapid/evolving topics, include a supersession/deprecation/change check
  through the as-of date.
- Every query phase is evidence.
- Set temporal_role=historical_evidence for durable/primary background evidence,
  independent_validation for third-party testing, current_landscape for a
  current catalog/status gap, recent_changes for a supersession gap, otherwise none.
- Each query gets a one-sentence reason.
- source_policy_notes names both settling sources and sources to treat only as
  claims requiring verification.

Constraints:
- Older sources can establish history or durable evidence, but cannot establish
  current availability/status unless the discovery evidence shows they remain current.
- If discovery did not establish the current landscape, use queries that close
  that gap instead of anchoring to an unverified version."""


def plan_discovery(
    backend: LLMBackend,
    brief: ResearchBrief,
    *,
    as_of_date: date,
    max_queries: int = 2,
) -> DiscoveryPlan:
    input_text = (
        f"Research brief:\n"
        f"- Topic: {brief.topic}\n"
        f"- Intended use: {brief.intended_use}\n"
        f"- Scope: {brief.scope_constraints}\n"
        f"- Angle: {brief.desired_angle}\n"
        f"- Inclusive as-of date: {as_of_date.isoformat()}"
    )
    plan = backend.structured(
        DISCOVERY_INSTRUCTIONS.format(
            as_of_date=as_of_date.isoformat(),
            max_discovery_queries=max_queries,
        ),
        input_text,
        DiscoveryPlan,
    )
    plan.temporal_scope.as_of_date = as_of_date
    plan.searches = [
        q.model_copy(update={"phase": "discovery"})
        for q in plan.searches[:max_queries]
    ]
    if not plan.searches:
        plan.searches = [
            SearchQuery(
                query=f"{brief.topic} current latest {as_of_date.year}",
                reason="Establish the current landscape before targeted evidence search.",
                phase="discovery",
                temporal_role="current_landscape",
            )
        ]
    if plan.temporal_scope.requires_current_verification:
        by_role = {query.temporal_role for query in plan.searches}
        if "current_landscape" not in by_role:
            plan.searches.insert(
                0,
                SearchQuery(
                    query=f"{brief.topic} current official catalog {as_of_date.year}",
                    reason="Establish the authoritative current landscape.",
                    phase="discovery",
                    temporal_role="current_landscape",
                ),
            )
        by_role = {query.temporal_role for query in plan.searches}
        if "recent_changes" not in by_role:
            recent_query = SearchQuery(
                query=(
                    f"{brief.topic} latest releases changes deprecations "
                    f"replacements {as_of_date.year} official"
                ),
                reason="Check for recent changes and superseding state through the cutoff.",
                phase="discovery",
                temporal_role="recent_changes",
            )
            if len(plan.searches) >= max_queries:
                plan.searches[-1] = recent_query
            else:
                plan.searches.append(recent_query)
        plan.searches = plan.searches[:max_queries]
    return plan


def plan_evidence_searches(
    backend: LLMBackend,
    brief: ResearchBrief,
    temporal_scope: TemporalScope,
    discovery_sources: list[Source],
    *,
    max_queries: int,
) -> SearchPlan:
    source_blocks = []
    for source in discovery_sources:
        source_blocks.append(
            f"[{source.id}] {source.title}\n"
            f"url: {source.url}\n"
            f"material: {source.snippet}"
        )
    discovery_text = "\n\n---\n\n".join(source_blocks) or "No cited discovery material was returned."
    input_text = (
        f"Research brief:\n"
        f"- Topic: {brief.topic}\n"
        f"- Intended use: {brief.intended_use}\n"
        f"- Scope: {brief.scope_constraints}\n"
        f"- Angle: {brief.desired_angle}\n\n"
        f"Temporal scope:\n{temporal_scope.model_dump_json(indent=2)}\n\n"
        f"Live discovery material:\n\n{discovery_text}"
    )
    plan = backend.structured(
        EVIDENCE_INSTRUCTIONS.format(
            as_of_date=temporal_scope.as_of_date.isoformat(),
            max_queries=max_queries,
        ),
        input_text,
        SearchPlan,
    )
    plan.searches = [
        q.model_copy(update={"phase": "evidence"})
        for q in plan.searches[:max_queries]
    ]
    return plan
