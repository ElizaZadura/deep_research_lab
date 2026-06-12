"""Planner: brief -> search strategy with a source policy."""

from ..llm import LLMBackend
from ..models import ResearchBrief, SearchPlan

INSTRUCTIONS = """You are a research planner. Given a locked research brief, produce
a search strategy.

Rules:
- Plan between 3 and {max_queries} queries, most important first.
- Treat the internet as adversarial. At least one query must target primary
  sources (studies, official documents, filings, government data) and at least
  one must deliberately surface the strongest claims that will need scrutiny
  (vendor numbers, viral statistics) so they can be evaluated rather than ignored.
- Each query gets a one-sentence reason.
- source_policy_notes: name the specific kinds of sources that settle questions
  on this topic, and the kinds that should be treated as claims to verify."""


def plan_searches(backend: LLMBackend, brief: ResearchBrief, max_queries: int = 6) -> SearchPlan:
    input_text = (
        f"Research brief:\n"
        f"- Topic: {brief.topic}\n"
        f"- Intended use: {brief.intended_use}\n"
        f"- Scope: {brief.scope_constraints}\n"
        f"- Angle: {brief.desired_angle}"
    )
    plan = backend.structured(INSTRUCTIONS.format(max_queries=max_queries), input_text, SearchPlan)
    plan.searches = plan.searches[:max_queries]
    return plan
