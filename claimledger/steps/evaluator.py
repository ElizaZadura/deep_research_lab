"""
Evaluator: the v2 critical piece. Interrogates each claim's evidence and
assigns structured signals from the fixed flag vocabulary.

The evaluator answers two questions per claim:
  - Why should this claim be trusted?
  - What signals suggest it shouldn't be?

It outputs ONLY flags and a one-sentence note. It never outputs a confidence
level - confidence is computed deterministically in scoring.py.
"""

from datetime import date

from ..flags import vocabulary_for_prompt
from ..llm import LLMBackend
from ..models import (
    ClaimEvaluation,
    EvaluationResult,
    ExtractedClaim,
    Source,
)

INSTRUCTIONS = """You are an evidence evaluator. For each claim, interrogate its
evidence and sources, then assign signals from the EXACT vocabulary below.
Do not invent flags. Assign every flag that genuinely applies and no others.

{vocabulary}

Judging guidance:
- Judge the EVIDENCE BEHIND the claim, not whether the claim sounds plausible.
- A fluent, confident claim with weak evidence deserves its flags. Fluency is
  not truth.
- self_serving applies whenever the source profits from belief in the claim,
  even if the claim might be true.
- A claim that accurately reports someone made an assertion ("Vendor X claims
  46%") is still flagged for the quality of the underlying assertion - the
  ledger tracks whether the 46% is trustworthy, not whether the vendor said it.
- If sources for a claim merely repeat each other (press release recycled by
  news sites), that is circular_sourcing, not corroboration.
- The research cutoff is {as_of_date}; temporal sensitivity is {temporal_sensitivity}.
  Apply outdated when evidence is too old to support a claim framed as current
  in this domain. Do not penalize older evidence solely for age when it supports
  a durable historical or empirical finding.
- note: one sentence naming the single most decisive strength or weakness.

Return one evaluation per claim, in the same order, using the given claim ids."""


def evaluate_claims(
    backend: LLMBackend,
    claims: list[ExtractedClaim],
    sources_by_id: dict[str, Source],
    *,
    as_of_date: date,
    temporal_sensitivity: str,
) -> list[ClaimEvaluation]:
    blocks = []
    for i, claim in enumerate(claims, 1):
        source_lines = []
        for sid in claim.source_ids:
            s = sources_by_id.get(sid)
            if s:
                source_lines.append(
                    f"  - [{s.id}] {s.domain} ({s.publisher_type.value}, tier={s.tier.value}, "
                    f"published={s.published_at}, updated={s.updated_at}, "
                    f"retrieved={s.retrieved_at}): {s.title}"
                )
        blocks.append(
            f"[C{i}] {claim.claim}\n"
            f"evidence: \"{claim.evidence}\"\n"
            f"sources:\n" + "\n".join(source_lines)
        )
    input_text = "Claims to evaluate:\n\n" + "\n\n".join(blocks)
    instructions = INSTRUCTIONS.format(
        vocabulary=vocabulary_for_prompt(),
        as_of_date=as_of_date.isoformat(),
        temporal_sensitivity=temporal_sensitivity,
    )
    result = backend.structured(instructions, input_text, EvaluationResult, heavy=True)

    # Align evaluations to claims by id; synthesize a neutral evaluation for
    # any claim the model skipped so scoring never sees a hole.
    by_id = {e.claim_id.upper().strip(): e for e in result.evaluations}
    aligned: list[ClaimEvaluation] = []
    for i in range(1, len(claims) + 1):
        ev = by_id.get(f"C{i}")
        if ev is None:
            ev = ClaimEvaluation(
                claim_id=f"C{i}",
                red_flags=[],
                yellow_flags=[],
                positive_signals=[],
                note="Evaluator returned no judgment for this claim; scored on source tier alone.",
            )
        aligned.append(ev)
    return aligned
