"""
Canned fixtures for the MockBackend.

One coherent fake research run ("Do standing desks improve productivity?")
with a deliberately mixed evidence base: a peer-reviewed trial, a university
press release, a news write-up, a vendor landing page, and a personal blog.
This exercises every branch of the flag/scoring system offline.
"""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel

from .flags import PositiveSignal, RedFlag, YellowFlag
from .models import (
    ClaimEvaluation,
    DiscoveryPlan,
    EvaluationResult,
    ExtractedClaim,
    ExtractionResult,
    FreshnessAudit,
    FollowUpQuestions,
    ReportData,
    ResearchBrief,
    SearchPlan,
    SearchQuery,
    SourceMetadataResult,
    SourceTemporalMetadata,
    TemporalEvidenceReview,
    TemporalScope,
)


def search(query: str):
    from .llm import Citation, SearchOutcome

    q = query.lower()
    if "study" in q or "trial" in q or "research" in q:
        return SearchOutcome(
            text=(
                "A 2018 randomized controlled trial of 146 NHS office workers "
                "(the SMArT Work study, published in the BMJ) found that "
                "sit-stand desk users reduced sitting time by 82 minutes per day "
                "at 12 months and reported small improvements in self-rated "
                "work performance. A University of Leicester press release about "
                "the same trial described the productivity findings as promising."
            ),
            citations=[
                Citation(
                    url="https://www.bmj.com/content/363/bmj.k3870",
                    title="SMArT Work cluster RCT - BMJ",
                    evidence="A 2018 randomized controlled trial of 146 NHS office workers found that sit-stand desk users reduced sitting time by 82 minutes per day at 12 months.",
                ),
                Citation(
                    url="https://le.ac.uk/news/2018/smart-work-trial",
                    title="Standing desk trial - University of Leicester",
                    evidence="A University of Leicester release described the 2018 trial's productivity findings as promising.",
                ),
            ],
        )
    if "vendor" in q or "claim" in q or "market" in q:
        return SearchOutcome(
            text=(
                "Desk manufacturer UpLift Co. states on its product page that "
                "standing desks boost productivity by 46%, citing an internal "
                "survey of its customers. A Texas A&M call-center study from "
                "2016 reported about 45% higher call productivity in stand-capable "
                "workstation users, which several vendor pages reference."
            ),
            citations=[
                Citation(
                    url="https://www.upliftco.example/standing-desk-productivity",
                    title="UpLift Co. - Why standing desks",
                    evidence="UpLift Co. states that standing desks boost productivity by 46%, citing an internal customer survey.",
                ),
                Citation(
                    url="https://www.tamu.edu/news/call-center-study",
                    title="Texas A&M call center study",
                    evidence="A 2016 Texas A&M call-center study reported about 45% higher call productivity in stand-capable workstation users.",
                ),
            ],
        )
    return SearchOutcome(
        text=(
            "Coverage in the general press is mixed. A Guardian article notes "
            "experts say evidence for productivity gains is weaker than for "
            "health outcomes. A personal blog post by a software developer "
            "reports feeling twice as productive after one week standing, and "
            "predicts most offices will be standing-only within five years."
        ),
        citations=[
            Citation(
                url="https://www.theguardian.com/money/standing-desks-evidence",
                title="Standing desks: what the evidence says - The Guardian",
                evidence="A Guardian article notes that evidence for productivity gains is weaker than for health outcomes.",
            ),
            Citation(
                url="https://devblog.example.com/standing-desk-week-one",
                title="My standing desk week - dev blog",
                evidence="A developer reports feeling twice as productive after one week standing.",
            ),
        ],
    )


_QUESTIONS = FollowUpQuestions(
    questions=[
        "What will you use this research for (purchase decision, policy, article)?",
        "Any scope constraints - time window, region, or types of sources to prefer?",
        "Do you want the best case, the risks, or a balanced view?",
    ]
)

_BRIEF = ResearchBrief(
    topic="Do standing desks measurably improve office worker productivity?",
    intended_use="Personal purchase decision",
    scope_constraints="Peer-reviewed and reputable sources from the last 10 years, any region",
    desired_angle="balanced",
)

_TEMPORAL_SCOPE = TemporalScope(
    as_of_date=date(2026, 7, 30),
    sensitivity="stable",
    requires_current_verification=False,
    freshness_window_days=0,
    rationale="The core question concerns durable empirical evidence rather than a changing product state.",
)

_DISCOVERY_PLAN = DiscoveryPlan(
    temporal_scope=_TEMPORAL_SCOPE,
    searches=[
        SearchQuery(
            query="standing desk productivity current research study landscape",
            reason="Establish the available research landscape and check for later studies.",
            phase="discovery",
            temporal_role="current_landscape",
        ),
    ],
    success_criteria=[
        "Identify the strongest primary productivity studies.",
        "Check whether later evidence supersedes the known trial evidence.",
    ],
    source_policy_notes="Use current research indexes and primary studies.",
)

_PLAN = SearchPlan(
    searches=[
        SearchQuery(
            query="standing desk productivity randomized controlled trial study",
            reason="Find primary research",
            phase="evidence",
            temporal_role="historical_evidence",
        ),
        SearchQuery(
            query="standing desk vendor productivity claims marketing",
            reason="Surface vendor claims to scrutinize",
            phase="evidence",
            temporal_role="independent_validation",
        ),
        SearchQuery(
            query="standing desks productivity evidence press coverage",
            reason="Secondary coverage and expert framing",
            phase="evidence",
            temporal_role="independent_validation",
        ),
    ],
    source_policy_notes="Prioritize the BMJ trial and any independent replications; treat vendor figures as claims to verify, not evidence.",
)

_SOURCE_METADATA = SourceMetadataResult(
    sources=[
        SourceTemporalMetadata(
            source_id=f"S{i}",
            published_at=date(year, 1, 1),
            updated_at=None,
            date_basis="search_summary",
            supports_current_status=False,
            note="The year is explicit in the citation-local material.",
        )
        for i, year in enumerate((2018, 2018, 2016, 2016, 2018, 2020), 1)
    ]
)

_FRESHNESS = FreshnessAudit(
    as_of_date=date(2026, 7, 30),
    status="verified",
    current_state_verified=True,
    authoritative_current_source_ids=["S1"],
    latest_explicit_source_date=date(2020, 1, 1),
    coverage_through=date(2026, 7, 30),
    rationale="The searches checked the current evidence landscape and the question does not require a changing present-state catalog.",
    unresolved_temporal_gaps=[],
    follow_up_searches=[],
)

_TEMPORAL_REVIEW = TemporalEvidenceReview(
    authoritative_current_source_ids=["S1"],
    current_landscape_source_ids=[],
    supersession_source_ids=[],
    note="The current evidence landscape was checked through the cutoff.",
)

_EXTRACTION = ExtractionResult(
    claims=[
        ExtractedClaim(
            claim="Sit-stand desk users in the SMArT Work RCT reduced daily sitting time by 82 minutes at 12 months.",
            evidence="the SMArT Work study, published in the BMJ, found that sit-stand desk users reduced sitting time by 82 minutes per day at 12 months",
            source_ids=["S1", "S2"],
        ),
        ExtractedClaim(
            claim="The SMArT Work trial reported small improvements in self-rated work performance.",
            evidence="reported small improvements in self-rated work performance",
            source_ids=["S1"],
        ),
        ExtractedClaim(
            claim="UpLift Co. claims standing desks boost productivity by 46% based on an internal customer survey.",
            evidence="states on its product page that standing desks boost productivity by 46%, citing an internal survey of its customers",
            source_ids=["S3"],
        ),
        ExtractedClaim(
            claim="A 2016 Texas A&M call-center study reported about 45% higher call productivity for stand-capable workstation users.",
            evidence="A Texas A&M call-center study from 2016 reported about 45% higher call productivity in stand-capable workstation users",
            source_ids=["S4"],
        ),
        ExtractedClaim(
            claim="A developer blog reports feeling twice as productive after one week of standing desk use.",
            evidence="reports feeling twice as productive after one week standing",
            source_ids=["S6"],
        ),
    ],
    conflicts=[
        "Vendor and call-center figures (45-46% gains) are far larger than the small self-rated improvements found in the BMJ RCT.",
    ],
    gaps=[
        "No independent replication of the Texas A&M call-center productivity result was found.",
        "No data on knowledge-work productivity measured objectively (rather than self-rated).",
    ],
)

_EVALUATIONS = EvaluationResult(
    evaluations=[
        ClaimEvaluation(
            claim_id="C1",
            red_flags=[],
            yellow_flags=[],
            positive_signals=[PositiveSignal.PRIMARY_DATA, PositiveSignal.CLEAR_METHODOLOGY, PositiveSignal.NAMED_ACCOUNTABLE_SOURCE],
            note="Randomized controlled trial published in a major journal; strongest evidence in the set.",
        ),
        ClaimEvaluation(
            claim_id="C2",
            red_flags=[],
            yellow_flags=[YellowFlag.SMALL_SAMPLE],
            positive_signals=[PositiveSignal.PRIMARY_DATA],
            note="Self-rated outcome from a single trial; effect described as small.",
        ),
        ClaimEvaluation(
            claim_id="C3",
            red_flags=[RedFlag.SELF_SERVING, RedFlag.UNVERIFIABLE_NUMBER],
            yellow_flags=[],
            positive_signals=[],
            note="Vendor's own figure from an internal survey with no published methodology.",
        ),
        ClaimEvaluation(
            claim_id="C4",
            red_flags=[],
            yellow_flags=[YellowFlag.NO_INDEPENDENT_REPLICATION, YellowFlag.OVERGENERALIZED],
            positive_signals=[PositiveSignal.NAMED_ACCOUNTABLE_SOURCE],
            note="Single study in one call center; widely cited beyond what one setting supports.",
        ),
        ClaimEvaluation(
            claim_id="C5",
            red_flags=[RedFlag.VAGUE_ATTRIBUTION],
            yellow_flags=[YellowFlag.SMALL_SAMPLE, YellowFlag.SPECULATIVE],
            positive_signals=[],
            note="Single anecdote with a subjective measure.",
        ),
    ]
)

_REPORT = ReportData(
    short_summary=(
        "The best evidence (a BMJ randomized trial) supports modest, self-rated productivity "
        "improvements from sit-stand desks [C1][C2]. The dramatic 45-46% gains circulated by "
        "vendors trace to one unreplicated call-center study and an internal vendor survey, "
        "and do not survive scrutiny [C3][C4]."
    ),
    markdown_report=(
        "# Do standing desks improve productivity?\n\n"
        "## What the strong evidence says\n\n"
        "The SMArT Work randomized controlled trial found sit-stand desk users reduced daily "
        "sitting time by 82 minutes at 12 months [C1], with small improvements in self-rated "
        "work performance [C2].\n\n"
        "## Claims that do not hold up\n\n"
        "The widely quoted ~46% productivity boost is a vendor figure from an internal customer "
        "survey [C3]. The related 45% call-center result comes from a single 2016 study that has "
        "not been independently replicated and is routinely generalized far beyond call-center "
        "work [C4].\n\n"
        "## Weak signals\n\n"
        "Anecdotal reports of large personal gains exist but are subjective single cases [C5].\n\n"
        "## Conflicts and gaps\n\n"
        "Vendor figures conflict sharply with trial results. No objective measurements of "
        "knowledge-work productivity were found."
    ),
    follow_up_questions=[
        "Have any later RCTs measured objective productivity outcomes?",
        "What do studies say about standing desks and focus or cognitive performance?",
    ],
)


def respond(schema: type[BaseModel], input_text: str) -> BaseModel:
    fixtures: dict[type[BaseModel], BaseModel] = {
        FollowUpQuestions: _QUESTIONS,
        ResearchBrief: _BRIEF,
        DiscoveryPlan: _DISCOVERY_PLAN,
        SearchPlan: _PLAN,
        SourceMetadataResult: _SOURCE_METADATA,
        FreshnessAudit: _FRESHNESS,
        TemporalEvidenceReview: _TEMPORAL_REVIEW,
        ExtractionResult: _EXTRACTION,
        EvaluationResult: _EVALUATIONS,
        ReportData: _REPORT,
    }
    try:
        return fixtures[schema].model_copy(deep=True)
    except KeyError:
        raise ValueError(f"MockBackend has no fixture for schema {schema.__name__}") from None
