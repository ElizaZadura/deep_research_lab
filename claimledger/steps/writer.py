"""Writer: produces the report, constrained to the evaluated ledger.

The writer cannot invent facts. Confidence levels are already computed;
the writer's job is honest presentation - separating what is solid from
what is weak instead of smoothing everything into fluent certainty."""

from ..llm import LLMBackend
from ..models import (
    ClaimLedger,
    FreshnessAudit,
    ReportData,
    ResearchBrief,
    TemporalScope,
)

INSTRUCTIONS = """You write research reports from an evaluated claim ledger.
The ledger is the ONLY permitted source of facts.

Hard rules:
- Every factual statement must carry its claim reference, e.g. [C3].
- HIGH and MEDIUM confidence claims may be stated as findings (medium with
  appropriate hedging).
- LOW confidence claims may appear ONLY in a clearly labeled weak-signals /
  unverified-claims section, framed as claims that did not survive scrutiny -
  never woven into the narrative as facts.
- Address the listed conflicts explicitly: name both sides and which has the
  stronger evidence and why (use the flags and confidence levels).
- Acknowledge the listed gaps. Do not fill them with your own knowledge.
- No fact, number, name, or date may appear that is not in the ledger.
- The supplied temporal scope and freshness audit are permitted run metadata,
  not external facts. State the inclusive as-of date and coverage status near
  the beginning. Never describe coverage as complete or exhaustive.
- If freshness is partial or unverified, make that limitation prominent and do
  not give a definitive present-tense recommendation that depends on the
  unresolved current state.
- Distinguish current status, historical background, and durable older evidence.

Structure: title, temporal coverage, what the strong evidence says,
weaker/contested claims, conflicts, gaps. Markdown, concise - the reader values
honesty over volume."""


def write_report(
    backend: LLMBackend,
    brief: ResearchBrief,
    ledger: ClaimLedger,
    *,
    temporal_scope: TemporalScope,
    freshness_audit: FreshnessAudit,
) -> ReportData:
    claim_blocks = []
    for c in ledger.claims:
        flags = ", ".join(
            [f.value for f in c.red_flags]
            + [f.value for f in c.yellow_flags]
            + [f.value for f in c.positive_signals]
        ) or "none"
        domains = ", ".join(sorted({s.domain for s in c.sources}))
        claim_blocks.append(
            f"[{c.id}] ({c.confidence.upper()}) {c.claim}\n"
            f"  evidence: \"{c.evidence}\"\n"
            f"  domains: {domains}\n"
            f"  signals: {flags}\n"
            f"  note: {c.note}"
        )
    input_text = (
        f"Research brief:\n"
        f"- Topic: {brief.topic}\n"
        f"- Intended use: {brief.intended_use}\n"
        f"- Angle: {brief.desired_angle}\n\n"
        f"Temporal scope:\n{temporal_scope.model_dump_json(indent=2)}\n\n"
        f"Freshness audit:\n{freshness_audit.model_dump_json(indent=2)}\n\n"
        f"Claim ledger:\n\n" + "\n\n".join(claim_blocks)
        + "\n\nConflicts:\n" + ("\n".join(f"- {x}" for x in ledger.conflicts) or "- none")
        + "\n\nGaps:\n" + ("\n".join(f"- {x}" for x in ledger.gaps) or "- none")
    )
    return backend.structured(INSTRUCTIONS, input_text, ReportData, heavy=True)
