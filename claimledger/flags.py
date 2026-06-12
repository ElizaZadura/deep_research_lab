"""
The flag vocabulary - the fixed set of trust signals an evaluator may assign.

This is the marker-system philosophy applied to knowledge quality:
tag observable properties of evidence, never conclusions. Confidence is
computed from these flags in scoring.py, never assigned directly.

Red flags    = hard penalties (signals the claim should NOT be trusted)
Yellow flags = soft penalties (weakens the claim)
Positive     = trust-building signals

CORROBORATED is special: it is derived in code from the ledger structure
(2+ independent domains supporting the same claim), not assigned by the
evaluator. The evaluator schema excludes it.
"""

from enum import Enum


class RedFlag(str, Enum):
    NO_PRIMARY_SOURCE = "no_primary_source"
    VAGUE_ATTRIBUTION = "vague_attribution"
    SELF_SERVING = "self_serving"
    UNVERIFIABLE_NUMBER = "unverifiable_number"
    CIRCULAR_SOURCING = "circular_sourcing"


class YellowFlag(str, Enum):
    SMALL_SAMPLE = "small_sample"
    NO_INDEPENDENT_REPLICATION = "no_independent_replication"
    OUTDATED = "outdated"
    OVERGENERALIZED = "overgeneralized"
    SPECULATIVE = "speculative"


class PositiveSignal(str, Enum):
    PRIMARY_DATA = "primary_data"
    INDEPENDENT_VERIFICATION = "independent_verification"
    CLEAR_METHODOLOGY = "clear_methodology"
    NAMED_ACCOUNTABLE_SOURCE = "named_accountable_source"
    CORROBORATED = "corroborated"  # code-derived only, see module docstring


# Definitions shown to the evaluator agent AND rendered in reports,
# so the meaning of every flag is identical on both sides.
FLAG_DEFINITIONS: dict[str, str] = {
    RedFlag.NO_PRIMARY_SOURCE: "No traceable primary source exists for this claim; it rests entirely on secondhand reporting.",
    RedFlag.VAGUE_ATTRIBUTION: "Attribution is vague ('experts say', 'studies show') with no named, checkable origin.",
    RedFlag.SELF_SERVING: "The source benefits commercially or reputationally from the claim being believed (vendor touting its own product, advocacy group, etc.).",
    RedFlag.UNVERIFIABLE_NUMBER: "A statistic or figure is presented without methodology or source, making it impossible to verify.",
    RedFlag.CIRCULAR_SOURCING: "Multiple sources appear to trace back to the same single origin, creating false corroboration.",
    YellowFlag.SMALL_SAMPLE: "Evidence is anecdotal or based on a small sample.",
    YellowFlag.NO_INDEPENDENT_REPLICATION: "A finding that has not been independently replicated or verified by an unrelated party.",
    YellowFlag.OUTDATED: "The data or finding is old enough that it may no longer hold.",
    YellowFlag.OVERGENERALIZED: "A narrow finding is stretched into a broad conclusion.",
    YellowFlag.SPECULATIVE: "The claim is a forecast, projection, or opinion presented with factual framing.",
    PositiveSignal.PRIMARY_DATA: "The evidence comes from primary data: original research, official filings, government statistics, or first-party documentation.",
    PositiveSignal.INDEPENDENT_VERIFICATION: "An unrelated party with no stake in the outcome has verified the finding.",
    PositiveSignal.CLEAR_METHODOLOGY: "The source explains how the result was obtained well enough to be checked or reproduced.",
    PositiveSignal.NAMED_ACCOUNTABLE_SOURCE: "A named person or institution stakes its reputation on the claim.",
    PositiveSignal.CORROBORATED: "Two or more independent domains support the same claim (computed from the ledger, not judged).",
}


def vocabulary_for_prompt() -> str:
    """Render the assignable vocabulary as prompt text for the evaluator."""
    lines = ["RED FLAGS (hard penalties):"]
    lines += [f"- {f.value}: {FLAG_DEFINITIONS[f]}" for f in RedFlag]
    lines.append("\nYELLOW FLAGS (soft penalties):")
    lines += [f"- {f.value}: {FLAG_DEFINITIONS[f]}" for f in YellowFlag]
    lines.append("\nPOSITIVE SIGNALS:")
    lines += [
        f"- {f.value}: {FLAG_DEFINITIONS[f]}"
        for f in PositiveSignal
        if f is not PositiveSignal.CORROBORATED
    ]
    return "\n".join(lines)
