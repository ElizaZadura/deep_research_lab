"""Extractor: pulls claims + verbatim evidence from collected sources.

Extraction is separated from interpretation: this step records what the
sources assert and which sources assert it. It does NOT judge whether the
assertions should be trusted - that is the evaluator's job."""

from ..llm import LLMBackend
from ..models import ExtractionResult, ResearchBrief, Source

INSTRUCTIONS = """You extract factual claims from research source material.

Given sources (each with an id, url, publisher metadata, and the text the search
surfaced from it), produce the claim list for a claim ledger.

Rules:
- Each claim is ONE self-contained factual assertion.
- evidence must be verbatim or near-verbatim text from the source material -
  never your own paraphrase of what the sources probably mean.
- source_ids lists EVERY source whose text supports the claim. If two sources
  assert the same thing, that is one claim with two source_ids, not two claims.
- Extract claims the sources actually make, including dubious ones (vendor
  numbers, viral statistics). Recording a claim is not endorsing it - dubious
  claims must enter the ledger so they can be evaluated and flagged.
- Do NOT invent, infer, or merge beyond what the text states.
- conflicts: note every point where sources disagree, naming both sides.
- gaps: questions important to the research brief that the sources leave open."""


def extract_claims(
    backend: LLMBackend, brief: ResearchBrief, sources: list[Source]
) -> ExtractionResult:
    blocks = []
    for s in sources:
        blocks.append(
            f"[{s.id}] {s.title}\n"
            f"url: {s.url}\n"
            f"publisher: {s.publisher_type.value} | tier: {s.tier.value}\n"
            f"material:\n{s.snippet}"
        )
    input_text = (
        f"Research topic: {brief.topic}\n"
        f"Angle: {brief.desired_angle}\n\n"
        f"Sources:\n\n" + "\n\n---\n\n".join(blocks)
    )
    result = backend.structured(INSTRUCTIONS, input_text, ExtractionResult, heavy=True)

    # Drop hallucinated source references rather than letting them poison scoring.
    valid_ids = {s.id for s in sources}
    for claim in result.claims:
        claim.source_ids = [sid for sid in claim.source_ids if sid in valid_ids]
    result.claims = [c for c in result.claims if c.source_ids]
    return result
