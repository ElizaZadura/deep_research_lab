"""
Deterministic confidence scoring.

Confidence is COMPUTED from observable signals, never assigned by a model.
The arithmetic is intentionally simple and fully exposed via ScoreBreakdown
so every rating in a report can be audited.

    raw_score = tier_base
              + 1 per positive signal
              + 2 corroboration bonus (2+ independent domains)
              - 2 per red flag
              - 1 per yellow flag

    high   : raw_score >= 5
    medium : 2 <= raw_score < 5
    low    : raw_score < 2

Hard caps (applied after thresholds, because some signals should never be
outweighed by volume of soft positives):
    - any red flag          -> at most medium
    - two or more red flags -> low
    - sole source is OPINION tier and uncorroborated -> low
"""

from .flags import PositiveSignal
from .models import (
    ClaimEvaluation,
    Confidence,
    LedgerClaim,
    ScoreBreakdown,
    Source,
    SourceTier,
)

TIER_BASE: dict[SourceTier, int] = {
    SourceTier.PRIMARY: 3,
    SourceTier.SECONDARY: 2,
    SourceTier.VENDOR: 1,
    SourceTier.OPINION: 0,
    SourceTier.EXCLUDED: 0,  # should never reach scoring, but defined
}

POSITIVE_POINT = 1
RED_PENALTY = 2
YELLOW_PENALTY = 1
CORROBORATION_BONUS = 2
CORROBORATION_THRESHOLD = 2  # distinct domains

HIGH_THRESHOLD = 5
MEDIUM_THRESHOLD = 2


def best_tier(sources: list[Source]) -> SourceTier:
    """The strongest tier among a claim's sources sets the base."""
    if not sources:
        return SourceTier.OPINION
    order = [SourceTier.PRIMARY, SourceTier.SECONDARY, SourceTier.VENDOR, SourceTier.OPINION]
    for tier in order:
        if any(s.tier == tier for s in sources):
            return tier
    return SourceTier.OPINION


def corroborating_domains(sources: list[Source]) -> int:
    return len({s.domain for s in sources if s.domain})


def compute_score(
    sources: list[Source],
    evaluation: ClaimEvaluation,
    n_domains: int,
) -> tuple[Confidence, ScoreBreakdown]:
    tier = best_tier(sources)
    tier_base = TIER_BASE[tier]

    # CORROBORATED is code-derived; strip it if the evaluator emitted it anyway.
    positives = [p for p in evaluation.positive_signals if p is not PositiveSignal.CORROBORATED]
    positive_points = POSITIVE_POINT * len(positives)
    red_penalty = RED_PENALTY * len(evaluation.red_flags)
    yellow_penalty = YELLOW_PENALTY * len(evaluation.yellow_flags)
    corroboration_bonus = CORROBORATION_BONUS if n_domains >= CORROBORATION_THRESHOLD else 0

    raw = tier_base + positive_points + corroboration_bonus - red_penalty - yellow_penalty

    if raw >= HIGH_THRESHOLD:
        confidence: Confidence = "high"
    elif raw >= MEDIUM_THRESHOLD:
        confidence = "medium"
    else:
        confidence = "low"

    cap: str | None = None
    if len(evaluation.red_flags) >= 2:
        cap = "two or more red flags cap confidence at low"
        confidence = "low"
    elif len(evaluation.red_flags) == 1 and confidence == "high":
        cap = "a red flag caps confidence at medium"
        confidence = "medium"
    elif (
        tier is SourceTier.OPINION
        and n_domains < CORROBORATION_THRESHOLD
        and confidence != "low"
    ):
        cap = "uncorroborated opinion-tier source caps confidence at low"
        confidence = "low"

    breakdown = ScoreBreakdown(
        tier_base=tier_base,
        positive_points=positive_points,
        red_penalty=red_penalty,
        yellow_penalty=yellow_penalty,
        corroboration_bonus=corroboration_bonus,
        raw_score=raw,
        cap_applied=cap,
    )
    return confidence, breakdown


def finalize_claim(
    claim_id: str,
    claim: str,
    evidence: str,
    sources: list[Source],
    evaluation: ClaimEvaluation,
) -> LedgerClaim:
    """Assemble a fully scored ledger claim from its parts."""
    n_domains = corroborating_domains(sources)
    confidence, breakdown = compute_score(sources, evaluation, n_domains)

    positives = list(evaluation.positive_signals)
    if n_domains >= CORROBORATION_THRESHOLD and PositiveSignal.CORROBORATED not in positives:
        positives.append(PositiveSignal.CORROBORATED)
    elif n_domains < CORROBORATION_THRESHOLD and PositiveSignal.CORROBORATED in positives:
        positives.remove(PositiveSignal.CORROBORATED)

    return LedgerClaim(
        id=claim_id,
        claim=claim,
        evidence=evidence,
        sources=sources,
        corroborating_domains=n_domains,
        red_flags=list(evaluation.red_flags),
        yellow_flags=list(evaluation.yellow_flags),
        positive_signals=positives,
        note=evaluation.note,
        confidence=confidence,
        score=breakdown,
    )
