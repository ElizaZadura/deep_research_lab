"""Intake: clarifying questions, then a locked research brief."""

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
specific. If an answer is missing or vague, choose a sensible conservative default
(balanced angle, last 10 years, reputable sources) rather than inventing user intent."""


def generate_questions(backend: LLMBackend, topic: str) -> FollowUpQuestions:
    return backend.structured(QUESTIONS_INSTRUCTIONS, f"Research topic: {topic}", FollowUpQuestions)


def build_brief(backend: LLMBackend, topic: str, qa: dict[str, str]) -> ResearchBrief:
    qa_text = "\n".join(f"Q: {q}\nA: {a or 'Not answered'}" for q, a in qa.items())
    input_text = f"Original topic: {topic}\n\nClarifying questions and answers:\n{qa_text}"
    return backend.structured(BRIEF_INSTRUCTIONS, input_text, ResearchBrief)


def default_brief(topic: str) -> ResearchBrief:
    """Non-interactive fallback when intake is skipped."""
    return ResearchBrief(
        topic=topic,
        intended_use="General understanding",
        scope_constraints="Reputable sources, roughly the last 10 years, any region",
        desired_angle="balanced",
    )
