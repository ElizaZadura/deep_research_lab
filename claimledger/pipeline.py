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
from .models import ClaimLedger, ReportData, ResearchBrief, ResearchPlan, Source
from .report_html import render_html
from .scoring import finalize_claim
from .steps import evaluator, extractor, planner, searcher, temporal, writer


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
    max_freshness_followups: int = 2,
    status: Callable[[str], None] = print,
) -> RunResult:
    started = datetime.now()
    as_of_date = started.date()
    run_dir = out_root / started.strftime("%Y%m%d-%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)
    timings: dict[str, float] = {}

    def timed(name: str) -> Iterator[None]:
        t0 = datetime.now()
        yield
        timings[name] = (datetime.now() - t0).total_seconds()

    _save(run_dir, "brief.json", brief)
    _save(run_dir, "run_context.json", {
        "started_at": started.isoformat(),
        "as_of_date": as_of_date.isoformat(),
        "timezone": started.astimezone().tzname(),
    })
    status(f"Run dir: {run_dir}")

    # Current-state topics need at least one landscape query, one explicit
    # recent-change/supersession query, and one targeted evidence query.
    max_queries = max(3, max_queries)
    discovery_budget = min(2, max_queries - 1)

    status(f"Planning current-landscape discovery (as of {as_of_date})...")
    for _ in timed("plan"):
        discovery_plan = planner.plan_discovery(
            backend,
            brief,
            as_of_date=as_of_date,
            max_queries=discovery_budget,
        )
    status(f"  -> {len(discovery_plan.searches)} discovery queries planned")

    status("Discovering the current landscape...")
    for _ in timed("discovery_search"):
        discovery_sources, discovery_traces = searcher.execute_queries(
            backend,
            discovery_plan.searches,
            as_of_date=as_of_date,
            retrieved_at=datetime.now(),
        )
    status(f"  -> {len(discovery_sources)} discovery sources collected")

    evidence_budget = max(1, max_queries - len(discovery_plan.searches))
    status("Planning targeted evidence searches from live discovery...")
    for _ in timed("evidence_plan"):
        evidence_plan = planner.plan_evidence_searches(
            backend,
            brief,
            discovery_plan.temporal_scope,
            discovery_sources,
            max_queries=evidence_budget,
        )
    status(f"  -> {len(evidence_plan.searches)} evidence queries planned")

    status("Searching for targeted evidence...")
    for _ in timed("evidence_search"):
        evidence_sources, evidence_traces = searcher.execute_queries(
            backend,
            evidence_plan.searches,
            as_of_date=as_of_date,
            retrieved_at=datetime.now(),
            existing_urls={source.url for source in discovery_sources},
            start_index=len(discovery_sources) + 1,
        )
    sources = discovery_sources + evidence_sources
    traces = discovery_traces + evidence_traces
    if not sources:
        raise RuntimeError("No sources collected - cannot build a ledger from nothing.")

    status("Recording source dates and current-status evidence...")
    for _ in timed("source_dates"):
        source_metadata = temporal.enrich_source_dates(
            backend,
            sources,
            as_of_date=as_of_date,
        )

    brief_text = (
        f"- Topic: {brief.topic}\n"
        f"- Intended use: {brief.intended_use}\n"
        f"- Scope: {brief.scope_constraints}\n"
        f"- Angle: {brief.desired_angle}"
    )
    status("Auditing temporal coverage...")
    for _ in timed("freshness_audit"):
        initial_audit = temporal.audit_freshness(
            backend,
            brief_text,
            discovery_plan.temporal_scope,
            sources,
            discovery_plan.searches + evidence_plan.searches,
            max_follow_up_queries=max_freshness_followups,
        )

    followup_queries = initial_audit.follow_up_searches
    final_audit = initial_audit
    followup_metadata = None
    if followup_queries:
        status(
            f"  -> coverage {initial_audit.status}; running "
            f"{len(followup_queries)} freshness follow-up search(es)"
        )
        for _ in timed("freshness_followup_search"):
            followup_sources, followup_traces = searcher.execute_queries(
                backend,
                followup_queries,
                as_of_date=as_of_date,
                retrieved_at=datetime.now(),
                existing_urls={source.url for source in sources},
                start_index=len(sources) + 1,
            )
        sources.extend(followup_sources)
        traces.extend(followup_traces)
        if followup_sources:
            for _ in timed("freshness_followup_dates"):
                followup_metadata = temporal.enrich_source_dates(
                    backend,
                    followup_sources,
                    as_of_date=as_of_date,
                )
        for _ in timed("freshness_reaudit"):
            final_audit = temporal.audit_freshness(
                backend,
                brief_text,
                discovery_plan.temporal_scope,
                sources,
                discovery_plan.searches + evidence_plan.searches + followup_queries,
                max_follow_up_queries=0,
            )
    status(
        f"  -> temporal coverage: {final_audit.status} "
        f"(through {final_audit.coverage_through or 'unknown'})"
    )

    plan = ResearchPlan(
        temporal_scope=discovery_plan.temporal_scope,
        discovery_searches=discovery_plan.searches,
        evidence_searches=evidence_plan.searches,
        freshness_followup_searches=followup_queries,
        discovery_success_criteria=discovery_plan.success_criteria,
        source_policy_notes=(
            f"Discovery: {discovery_plan.source_policy_notes}\n"
            f"Evidence: {evidence_plan.source_policy_notes}"
        ),
    )
    _save(run_dir, "plan.json", plan)
    _save(run_dir, "search_trace.json", traces)
    _save(run_dir, "sources.json", [s.model_dump() for s in sources])
    _save(run_dir, "source_metadata.json", {
        "initial": source_metadata.model_dump(),
        "followup": followup_metadata.model_dump() if followup_metadata else None,
    })
    _save(run_dir, "freshness.json", {
        "initial": initial_audit.model_dump(),
        "final": final_audit.model_dump(),
    })
    status(f"  -> {len(sources)} unique cited sources collected")

    status("Extracting claims and evidence...")
    for _ in timed("extract"):
        extraction = extractor.extract_claims(
            backend,
            brief,
            sources,
            temporal_scope=discovery_plan.temporal_scope,
            freshness_audit=final_audit,
        )
    _save(run_dir, "extraction.json", extraction)
    status(f"  -> {len(extraction.claims)} claims extracted")

    status("Evaluating evidence (flag assignment)...")
    sources_by_id = {s.id: s for s in sources}
    for _ in timed("evaluate"):
        evaluations = evaluator.evaluate_claims(
            backend,
            extraction.claims,
            sources_by_id,
            as_of_date=as_of_date,
            temporal_sensitivity=discovery_plan.temporal_scope.sensitivity,
        )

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
        report = writer.write_report(
            backend,
            brief,
            ledger,
            temporal_scope=discovery_plan.temporal_scope,
            freshness_audit=final_audit,
        )
    _save(run_dir, "report.json", report)
    (run_dir / "report.md").write_text(report.markdown_report, encoding="utf-8")

    html = render_html(
        brief,
        ledger,
        report,
        generated=started,
        temporal_scope=discovery_plan.temporal_scope,
        freshness_audit=final_audit,
    )
    (run_dir / "report.html").write_text(html, encoding="utf-8")

    _save(run_dir, "meta.json", {
        "started": started.isoformat(),
        "finished": datetime.now().isoformat(),
        "timings_seconds": timings,
        "counts": {
            "queries": len(plan.searches),
            "queries_discovery": len(plan.discovery_searches),
            "queries_evidence": len(plan.evidence_searches),
            "queries_freshness_followup": len(plan.freshness_followup_searches),
            "sources": len(sources),
            "claims": len(ledger.claims),
            **{f"confidence_{k}": v for k, v in counts.items()},
        },
        "temporal_coverage": {
            "as_of_date": as_of_date.isoformat(),
            "sensitivity": discovery_plan.temporal_scope.sensitivity,
            "status": final_audit.status,
            "coverage_through": (
                final_audit.coverage_through.isoformat()
                if final_audit.coverage_through else None
            ),
            "current_state_verified": final_audit.current_state_verified,
        },
        "models": {
            key: getattr(backend, key)
            for key in ("model_light", "model_search", "model_heavy")
            if hasattr(backend, key)
        },
        "backend": type(backend).__name__,
    })
    status(f"Done. Report: {run_dir / 'report.html'}")
    return RunResult(
        brief=brief, sources=sources, ledger=ledger, report=report,
        run_dir=run_dir, timings=timings,
    )
