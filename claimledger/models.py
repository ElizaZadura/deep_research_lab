"""
Pydantic schemas for the trust-aware research pipeline.

Two kinds of models live here:
- LLM-output schemas (what a model step must return) - all fields required,
  so they stay compatible with strict structured-output mode.
- Pipeline models (enriched in code) - may carry defaults and computed fields.
"""

from datetime import date, datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

from .flags import PositiveSignal, RedFlag, YellowFlag


class SourceTier(str, Enum):
    """Source quality ladder. The internet is treated as adversarial."""
    PRIMARY = "primary"        # papers, official docs, filings, gov data
    SECONDARY = "secondary"    # reputable news, established analysts
    VENDOR = "vendor"          # company material, allowed but labeled
    OPINION = "opinion"        # blogs/opinion, framing only
    EXCLUDED = "excluded"      # social media, never used


class PublisherType(str, Enum):
    GOVERNMENT = "government"
    ACADEMIC = "academic"
    NEWS = "news"
    VENDOR = "vendor"
    BLOG = "blog"
    SOCIAL = "social"
    REFERENCE = "reference"    # encyclopedias, standards bodies
    UNKNOWN = "unknown"


Confidence = Literal["high", "medium", "low"]
TemporalSensitivity = Literal["stable", "evolving", "rapid"]
FreshnessStatus = Literal["verified", "partial", "unverified"]
SearchPhase = Literal["discovery", "evidence", "freshness_followup"]
TemporalRole = Literal[
    "current_landscape",
    "recent_changes",
    "historical_evidence",
    "independent_validation",
    "none",
]


# --------------------------------------------------------------------------
# Intake
# --------------------------------------------------------------------------

class FollowUpQuestions(BaseModel):
    """LLM output: clarifying questions asked before any searching."""
    questions: list[str] = Field(description="Exactly 3 short clarifying questions")


class ResearchBrief(BaseModel):
    """LLM output: the locked specification that gates all downstream work."""
    topic: str = Field(description="The refined research topic, one sentence")
    intended_use: str = Field(description="What the user will do with the answer")
    scope_constraints: str = Field(description="Time window, region, depth, source constraints")
    desired_angle: Literal["best_case", "risks", "balanced"] = Field(
        description="Which framing the user asked for"
    )


# --------------------------------------------------------------------------
# Planning
# --------------------------------------------------------------------------

class TemporalScope(BaseModel):
    """The explicit time contract for a research run."""
    as_of_date: date = Field(description="Inclusive evidence cutoff for the run")
    sensitivity: TemporalSensitivity = Field(
        description="How quickly the topic's current state can materially change"
    )
    requires_current_verification: bool = Field(
        description="Whether authoritative current-state verification is required"
    )
    freshness_window_days: int = Field(
        ge=0,
        description="Preferred maximum age for current-state evidence; 0 when no fixed age applies",
    )
    rationale: str = Field(description="Why this temporal classification and window fit the topic")


class SearchQuery(BaseModel):
    query: str = Field(description="The exact search string to execute")
    reason: str = Field(description="What this query is meant to surface")
    phase: SearchPhase = Field(description="The pipeline phase that owns this query")
    temporal_role: TemporalRole = Field(
        description="The explicit temporal/evidence purpose used by deterministic coverage checks"
    )


class DiscoveryPlan(BaseModel):
    """First-pass, version-agnostic discovery of the current landscape."""
    temporal_scope: TemporalScope
    searches: list[SearchQuery] = Field(description="One or two current-landscape discovery queries")
    success_criteria: list[str] = Field(
        description="Facts that must be established before targeted evidence planning"
    )
    source_policy_notes: str = Field(
        description="Authoritative source types needed to establish the current landscape"
    )


class SearchPlan(BaseModel):
    """Second-pass evidence strategy, grounded in live discovery results."""
    searches: list[SearchQuery] = Field(description="Queries to run, most important first")
    source_policy_notes: str = Field(
        description="Guidance on which kinds of sources matter most for this topic"
    )


class ResearchPlan(BaseModel):
    """Complete auditable search strategy assembled from both planning passes."""
    temporal_scope: TemporalScope
    discovery_searches: list[SearchQuery]
    evidence_searches: list[SearchQuery]
    freshness_followup_searches: list[SearchQuery] = Field(default_factory=list)
    discovery_success_criteria: list[str]
    source_policy_notes: str

    @property
    def searches(self) -> list[SearchQuery]:
        return (
            self.discovery_searches
            + self.evidence_searches
            + self.freshness_followup_searches
        )


# --------------------------------------------------------------------------
# Search results
# --------------------------------------------------------------------------

class Source(BaseModel):
    """A single collected source. Built in code from real search citations."""
    id: str                                  # "S1", "S2", ...
    url: str
    title: str
    domain: str
    publisher_type: PublisherType
    tier: SourceTier
    snippet: str                             # text the search surfaced from this source
    query: str                               # the query that found it
    search_phase: SearchPhase = "evidence"
    published_at: date | None = None
    updated_at: date | None = None
    retrieved_at: datetime | None = None
    date_basis: Literal["source_explicit", "search_summary", "url_inferred", "unknown"] = "unknown"
    supports_current_status: bool = False


class SourceTemporalMetadata(BaseModel):
    source_id: str
    published_at: date | None
    updated_at: date | None
    date_basis: Literal["source_explicit", "search_summary", "url_inferred", "unknown"]
    supports_current_status: bool = Field(
        description="Whether the material directly establishes status current at retrieval time"
    )
    note: str = Field(description="Short explanation of the date/status judgment")


class SourceMetadataResult(BaseModel):
    sources: list[SourceTemporalMetadata]


class TemporalEvidenceReview(BaseModel):
    """Narrow LLM task: identify authority, while code computes coverage."""
    authoritative_current_source_ids: list[str] = Field(
        description="Sources authoritative for the current state of the researched entity"
    )
    current_landscape_source_ids: list[str] = Field(
        description="Sources that directly establish the current landscape/catalog/status"
    )
    supersession_source_ids: list[str] = Field(
        description="Sources that directly establish recent changes, replacement, or supersession status"
    )
    note: str = Field(description="One sentence describing the strongest temporal evidence")


class FreshnessAudit(BaseModel):
    """Evidence-backed judgment of temporal coverage before claim extraction."""
    as_of_date: date
    status: FreshnessStatus
    current_state_verified: bool
    authoritative_current_source_ids: list[str]
    latest_explicit_source_date: date | None
    coverage_through: date | None = Field(
        description="As-of date only when verified; otherwise latest defensible coverage date"
    )
    rationale: str
    unresolved_temporal_gaps: list[str] = Field(
        description="Only gaps in date/current-state/supersession coverage, not general evidence gaps"
    )
    follow_up_searches: list[SearchQuery]



# --------------------------------------------------------------------------
# Claim extraction (LLM output)
# --------------------------------------------------------------------------

class ExtractedClaim(BaseModel):
    """One factual assertion pulled from the evidence by the extractor."""
    claim: str = Field(description="A single, self-contained factual assertion")
    evidence: str = Field(description="Verbatim or near-verbatim supporting text from the sources")
    source_ids: list[str] = Field(description="IDs of every source whose text supports this claim")


class ExtractionResult(BaseModel):
    claims: list[ExtractedClaim] = Field(description="Distinct claims; identical assertions merged")
    conflicts: list[str] = Field(description="Descriptions of points where sources disagree")
    gaps: list[str] = Field(description="Important questions the sources do not answer")


# --------------------------------------------------------------------------
# Evaluation (LLM output)
# --------------------------------------------------------------------------

class ClaimEvaluation(BaseModel):
    """The evaluator's structured signals for one claim. No confidence here -
    that is computed in scoring.py."""
    claim_id: str = Field(description="The id of the claim being evaluated, e.g. 'C1'")
    red_flags: list[RedFlag] = Field(description="Applicable red flags, empty list if none")
    yellow_flags: list[YellowFlag] = Field(description="Applicable yellow flags, empty list if none")
    positive_signals: list[PositiveSignal] = Field(
        description="Applicable positive signals, empty list if none"
    )
    note: str = Field(description="One sentence: the single most important caveat or strength")


class EvaluationResult(BaseModel):
    evaluations: list[ClaimEvaluation] = Field(description="One evaluation per claim, same order")


# --------------------------------------------------------------------------
# The ledger (assembled in code)
# --------------------------------------------------------------------------

class ScoreBreakdown(BaseModel):
    """Full arithmetic behind a confidence rating, so 'why' is always visible."""
    tier_base: int
    positive_points: int
    red_penalty: int
    yellow_penalty: int
    corroboration_bonus: int
    raw_score: int
    cap_applied: str | None = None           # human-readable cap rule, if one fired


class LedgerClaim(BaseModel):
    """A fully evaluated claim: extraction + signals + computed confidence."""
    id: str
    claim: str
    evidence: str
    sources: list[Source]
    corroborating_domains: int
    red_flags: list[RedFlag] = Field(default_factory=list)
    yellow_flags: list[YellowFlag] = Field(default_factory=list)
    positive_signals: list[PositiveSignal] = Field(default_factory=list)
    note: str = ""
    confidence: Confidence = "low"
    score: ScoreBreakdown | None = None


class ClaimLedger(BaseModel):
    """Single source of truth for the writer. No facts exist outside it."""
    claims: list[LedgerClaim] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)

    def by_confidence(self, level: Confidence) -> list[LedgerClaim]:
        return [c for c in self.claims if c.confidence == level]


# --------------------------------------------------------------------------
# Report (LLM output)
# --------------------------------------------------------------------------

class ReportData(BaseModel):
    short_summary: str = Field(description="2-3 sentence summary of what was found and how solid it is")
    markdown_report: str = Field(
        description="Full markdown report. Every factual statement carries a [C#] reference."
    )
    follow_up_questions: list[str] = Field(description="Suggested directions for further research")
