"""
Canned fixtures for the MockBackend.

One coherent fake research run ("Do standing desks improve productivity?")
with a deliberately mixed evidence base: a peer-reviewed trial, a university
press release, a news write-up, a vendor landing page, and a personal blog.
This exercises every branch of the flag/scoring system offline.
"""

from __future__ import annotations

from pydantic import BaseModel

from .flags import PositiveSignal, RedFlag, YellowFlag
from .models import (
    ClaimEvaluation,
    EvaluationResult,
    ExtractedClaim,
    ExtractionResult,
    FollowUpQuestions,
    ReportData,
    ResearchBrief,
    SearchPlan,
    SearchQuery,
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
                Citation(url="https://www.bmj.com/content/363/bmj.k3870", title="SMArT Work cluster RCT - BMJ"),
                Citation(url="https://le.ac.uk/news/2018/smart-work-trial", title="Standing desk trial - University of Leicester"),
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
                Citation(url="https://www.upliftco.example/standing-desk-productivity", title="UpLift Co. - Why standing desks"),
                Citation(url="https://www.tamu.edu/news/call-center-study", title="Texas A&M call center study"),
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
            Citation(url="https://www.theguardian.com/money/standing-desks-evidence", title="Standing desks: what the evidence says - The Guardian"),
            Citation(url="https://devblog.example.com/standing-desk-week-one", title="My standing desk week - dev blog"),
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

_PLAN = SearchPlan(
    searches=[
        SearchQuery(query="standing desk productivity randomized controlled trial study", reason="Find primary research"),
        SearchQuery(query="standing desk vendor productivity claims marketing", reason="Surface vendor claims to scrutinize"),
        SearchQuery(query="standing desks productivity evidence press coverage", reason="Secondary coverage and expert framing"),
    ],
    source_policy_notes="Prioritize the BMJ trial and any independent replications; treat vendor figures as claims to verify, not evidence.",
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
        SearchPlan: _PLAN,
        ExtractionResult: _EXTRACTION,
        EvaluationResult: _EVALUATIONS,
        ReportData: _REPORT,
    }
    try:
        return fixtures[schema].model_copy(deep=True)
    except KeyError:
        raise ValueError(f"MockBackend has no fixture for schema {schema.__name__}") from None
