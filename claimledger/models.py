"""
Pydantic schemas for the trust-aware research pipeline.

Two kinds of models live here:
- LLM-output schemas (what a model step must return) - all fields required,
  so they stay compatible with strict structured-output mode.
- Pipeline models (enriched in code) - may carry defaults and computed fields.
"""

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

class SearchQuery(BaseModel):
    query: str = Field(description="The exact search string to execute")
    reason: str = Field(description="What this query is meant to surface")


class SearchPlan(BaseModel):
    """LLM output: the complete search strategy."""
    searches: list[SearchQuery] = Field(description="Queries to run, most important first")
    source_policy_notes: str = Field(
        description="Guidance on which kinds of sources matter most for this topic"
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
