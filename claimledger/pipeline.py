"""
Pipeline orchestrator.

Brief -> Plan -> Search -> Extract -> Evaluate -> Score -> Write -> Render.

Every run leaves a fossil log: a runs/<timestamp>/ directory containing each
intermediate artifact as JSON plus the final report (markdown and HTML), so
any claim in any report can be traced back through evaluation, extraction,
and the raw sources that produced it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterator

from pydantic import BaseModel

from .llm import LLMBackend
from .models import ClaimLedger, ReportData, ResearchBrief, Source
from .report_html import render_html
from .scoring import finalize_claim
from .steps import evaluator, extractor, planner, searcher, writer


@dataclass
class RunResult:
    brief: ResearchBrief
    sources: list[Source]
    ledger: ClaimLedger
    report: ReportData
    run_dir: Path
    timings: dict[str, float] = field(default_factory=dict)


def _save(run_dir: Path, name: str, payload: BaseModel | list | dict) -> None:
    path = run_dir / name
    if isinstance(payload, BaseModel):
        path.write_text(payload.model_dump_json(indent=2), encoding="utf-8")
    else:
        path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")


def run_pipeline(
    backend: LLMBackend,
    brief: ResearchBrief,
    *,
    out_root: Path = Path("runs"),
    max_queries: int = 6,
    status: Callable[[str], None] = print,
) -> RunResult:
    started = datetime.now()
    run_dir = out_root / started.strftime("%Y%m%d-%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)
    timings: dict[str, float] = {}

    def timed(name: str) -> Iterator[None]:
        t0 = datetime.now()
        yield
        timings[name] = (datetime.now() - t0).total_seconds()

    _save(run_dir, "brief.json", brief)
    status(f"Run dir: {run_dir}")

    status("Planning search strategy...")
    for _ in timed("plan"):
        plan = planner.plan_searches(backend, brief, max_queries=max_queries)
    _save(run_dir, "plan.json", plan)
    status(f"  -> {len(plan.searches)} queries planned")

    status("Searching (collecting real sources)...")
    for _ in timed("search"):
        sources = searcher.execute_plan(backend, plan)
    _save(run_dir, "sources.json", [s.model_dump() for s in sources])
    status(f"  -> {len(sources)} unique sources collected")
    if not sources:
        raise RuntimeError("No sources collected - cannot build a ledger from nothing.")

    status("Extracting claims and evidence...")
    for _ in timed("extract"):
        extraction = extractor.extract_claims(backend, brief, sources)
    _save(run_dir, "extraction.json", extraction)
    status(f"  -> {len(extraction.claims)} claims extracted")

    status("Evaluating evidence (flag assignment)...")
    sources_by_id = {s.id: s for s in sources}
    for _ in timed("evaluate"):
        evaluations = evaluator.evaluate_claims(backend, extraction.claims, sources_by_id)

    # Deterministic scoring: signals + tier + corroboration -> confidence.
    ledger = ClaimLedger(conflicts=extraction.conflicts, gaps=extraction.gaps)
    for i, (claim, evaluation) in enumerate(zip(extraction.claims, evaluations), 1):
        claim_sources = [sources_by_id[sid] for sid in claim.source_ids if sid in sources_by_id]
        ledger.claims.append(
            finalize_claim(f"C{i}", claim.claim, claim.evidence, claim_sources, evaluation)
        )
    _save(run_dir, "ledger.json", ledger)
    counts = {lvl: len(ledger.by_confidence(lvl)) for lvl in ("high", "medium", "low")}
    status(f"  -> confidence: {counts['high']} high / {counts['medium']} medium / {counts['low']} low")

    status("Writing report (constrained to ledger)...")
    for _ in timed("write"):
        report = writer.write_report(backend, brief, ledger)
    _save(run_dir, "report.json", report)
    (run_dir / "report.md").write_text(report.markdown_report, encoding="utf-8")

    html = render_html(brief, ledger, report, generated=started)
    (run_dir / "report.html").write_text(html, encoding="utf-8")

    _save(run_dir, "meta.json", {
        "started": started.isoformat(),
        "finished": datetime.now().isoformat(),
        "timings_seconds": timings,
        "counts": {
            "queries": len(plan.searches),
            "sources": len(sources),
            "claims": len(ledger.claims),
            **{f"confidence_{k}": v for k, v in counts.items()},
        },
        "backend": type(backend).__name__,
    })
    status(f"Done. Report: {run_dir / 'report.html'}")
    return RunResult(
        brief=brief, sources=sources, ledger=ledger, report=report,
        run_dir=run_dir, timings=timings,
    )
