"""Intake: clarifying questions, then a locked research brief."""

from datetime import date

from ..llm import LLMBackend
from ..models import FollowUpQuestions, ResearchBrief

QUESTIONS_INSTRUCTIONS = """You scope research requests before any searching happens.
Given a raw topic, ask exactly 3 short clarifying questions covering:
1. The intended outcome or use of the research.
2. Scope constraints (time window, region, depth, preferred source types).
3. The desired angle: best case, risks, or balanced.
Keep each question to one sentence."""

BRIEF_INSTRUCTIONS = """You produce a locked research brief from a topic and the user's
answers to clarifying questions. The brief gates all downstream work, so make it
specific. The research will run as of {as_of_date}. If an answer is missing or
vague, choose a balanced angle and reputable sources. Scope evidence through the
as-of date. For current or rapidly changing questions, require verification of
the current state as of that date; do not substitute an arbitrary long lookback
window. For durable empirical questions, use the relevant historical evidence
without implying that old evidence establishes a current product/status claim."""


def generate_questions(backend: LLMBackend, topic: str) -> FollowUpQuestions:
    return backend.structured(QUESTIONS_INSTRUCTIONS, f"Research topic: {topic}", FollowUpQuestions)


def build_brief(
    backend: LLMBackend,
    topic: str,
    qa: dict[str, str],
    *,
    as_of_date: date | None = None,
) -> ResearchBrief:
    as_of_date = as_of_date or date.today()
    qa_text = "\n".join(f"Q: {q}\nA: {a or 'Not answered'}" for q, a in qa.items())
    input_text = (
        f"Original topic: {topic}\n"
        f"Inclusive as-of date: {as_of_date.isoformat()}\n\n"
        f"Clarifying questions and answers:\n{qa_text}"
    )
    return backend.structured(
        BRIEF_INSTRUCTIONS.format(as_of_date=as_of_date.isoformat()),
        input_text,
        ResearchBrief,
    )


def default_brief(topic: str, *, as_of_date: date | None = None) -> ResearchBrief:
    """Non-interactive fallback when intake is skipped."""
    as_of_date = as_of_date or date.today()
    return ResearchBrief(
        topic=topic,
        intended_use="General understanding",
        scope_constraints=(
            f"Reputable sources available through {as_of_date.isoformat()}, any region; "
            "verify current state for time-sensitive claims and retain older sources "
            "only where they provide relevant historical or durable evidence"
        ),
        desired_angle="balanced",
    )
