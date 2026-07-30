from datetime import date, datetime

from claimledger.llm import Citation, MockBackend, SearchOutcome, citation_local_evidence
from claimledger.models import (
    DiscoveryPlan,
    PublisherType,
    SearchQuery,
    Source,
    SourceMetadataResult,
    SourceTier,
    TemporalEvidenceReview,
    TemporalScope,
)
from claimledger.pipeline import run_pipeline
from claimledger.steps.intake import default_brief
from claimledger.steps.searcher import canonical_url, execute_queries
from claimledger.steps.temporal import audit_freshness


def test_citation_local_evidence_selects_only_containing_bullet():
    text = (
        "- 2026-07-01 — First source says alpha. [citation]\n"
        "- 2025-06-05 — Second source says beta. [citation]"
    )
    start = text.index("[citation]")
    evidence = citation_local_evidence(text, start, start + len("[citation]"))
    assert "alpha" in evidence
    assert "beta" not in evidence


def test_canonical_url_removes_tracking_but_preserves_real_parameters():
    url = "https://Example.com/models?id=7&utm_source=openai&hl=en#section"
    assert canonical_url(url) == "https://example.com/models?id=7&hl=en"


def test_execute_queries_keeps_citation_specific_evidence():
    class Backend(MockBackend):
        def web_search(self, query, **kwargs):
            return SearchOutcome(
                text="alpha material\nbeta material",
                citations=[
                    Citation("https://a.example/x", "A", evidence="alpha material"),
                    Citation("https://b.example/x", "B", evidence="beta material"),
                ],
                consulted_urls=[
                    "https://a.example/x",
                    "https://b.example/x",
                    "https://uncited.example/x",
                ],
            )

    sources, traces = execute_queries(
        Backend(),
        [
            SearchQuery(
                query="q",
                reason="r",
                phase="discovery",
                temporal_role="current_landscape",
            )
        ],
        as_of_date=date(2026, 7, 30),
        retrieved_at=datetime(2026, 7, 30, 12, 0),
    )
    assert [source.snippet for source in sources] == ["alpha material", "beta material"]
    assert all(source.search_phase == "discovery" for source in sources)
    assert len(traces[0]["consulted_urls"]) == 3


def test_rapid_topic_cannot_be_verified_without_authoritative_current_source():
    proposed = TemporalEvidenceReview(
        authoritative_current_source_ids=["NOT_A_SOURCE"],
        current_landscape_source_ids=["NOT_A_SOURCE"],
        supersession_source_ids=[],
        note="No valid authority.",
    )

    class Backend(MockBackend):
        def structured(self, instructions, input_text, schema, *, heavy=False):
            if schema is TemporalEvidenceReview:
                return proposed.model_copy(deep=True)
            return super().structured(instructions, input_text, schema, heavy=heavy)

    source = Source(
        id="S1",
        url="https://news.example/x",
        title="Old report",
        domain="news.example",
        publisher_type=PublisherType.NEWS,
        tier=SourceTier.SECONDARY,
        snippet="An older report.",
        query="q",
        search_phase="evidence",
        published_at=date(2026, 7, 1),
        retrieved_at=datetime(2026, 7, 30, 12, 0),
    )
    scope = TemporalScope(
        as_of_date=date(2026, 7, 30),
        sensitivity="rapid",
        requires_current_verification=True,
        freshness_window_days=120,
        rationale="Fast-changing product landscape.",
    )
    result = audit_freshness(
        Backend(),
        "- Topic: current model",
        scope,
        [source],
        [
            SearchQuery(
                query="q",
                reason="Check the current landscape.",
                phase="discovery",
                temporal_role="current_landscape",
            ),
            SearchQuery(
                query="q2",
                reason="Check recent changes.",
                phase="discovery",
                temporal_role="recent_changes",
            ),
        ],
    )
    assert result.status == "unverified"
    assert result.coverage_through == date(2026, 7, 1)


def test_current_undated_authoritative_catalog_can_verify_as_of_date():
    proposed = TemporalEvidenceReview(
        authoritative_current_source_ids=["S1"],
        current_landscape_source_ids=["S1"],
        supersession_source_ids=["S1"],
        note="The live official catalog and supersession index were checked.",
    )

    class Backend(MockBackend):
        def structured(self, instructions, input_text, schema, *, heavy=False):
            if schema is TemporalEvidenceReview:
                return proposed.model_copy(deep=True)
            return super().structured(instructions, input_text, schema, heavy=heavy)

    source = Source(
        id="S1",
        url="https://vendor.example/current-models",
        title="Current model catalog",
        domain="vendor.example",
        publisher_type=PublisherType.VENDOR,
        tier=SourceTier.VENDOR,
        snippet="Current models and their replacement status.",
        query="current model catalog changes 2026",
        search_phase="discovery",
        retrieved_at=datetime(2026, 7, 30, 12, 0),
        supports_current_status=True,
    )
    scope = TemporalScope(
        as_of_date=date(2026, 7, 30),
        sensitivity="rapid",
        requires_current_verification=True,
        freshness_window_days=120,
        rationale="Fast-changing product landscape.",
    )
    result = audit_freshness(
        Backend(),
        "- Topic: current model",
        scope,
        [source],
        [
            SearchQuery(
                query="current model catalog changes 2026",
                reason="Check current status and supersessions.",
                phase="discovery",
                temporal_role="current_landscape",
            ),
            SearchQuery(
                query="current model releases deprecations 2026",
                reason="Check recent changes and supersessions.",
                phase="discovery",
                temporal_role="recent_changes",
            )
        ],
    )
    assert result.status == "verified"
    assert result.coverage_through == date(2026, 7, 30)
    assert result.latest_explicit_source_date is None


def test_pipeline_runs_one_bounded_freshness_retry(tmp_path):
    class RetryBackend(MockBackend):
        audit_calls = 0

        def structured(self, instructions, input_text, schema, *, heavy=False):
            if schema is DiscoveryPlan:
                plan = super().structured(
                    instructions, input_text, schema, heavy=heavy
                )
                plan.temporal_scope.sensitivity = "rapid"
                plan.temporal_scope.requires_current_verification = True
                plan.temporal_scope.freshness_window_days = 120
                return plan
            if schema is SourceMetadataResult:
                metadata = super().structured(
                    instructions, input_text, schema, heavy=heavy
                )
                metadata.sources[0].supports_current_status = True
                return metadata
            if schema is TemporalEvidenceReview:
                self.audit_calls += 1
                if self.audit_calls == 1:
                    return TemporalEvidenceReview(
                        authoritative_current_source_ids=[],
                        current_landscape_source_ids=[],
                        supersession_source_ids=[],
                        note="No current authority was identified.",
                    )
                return TemporalEvidenceReview(
                    authoritative_current_source_ids=["S1"],
                    current_landscape_source_ids=["S1"],
                    supersession_source_ids=["S1"],
                    note="The follow-up established current authority.",
                )
            return super().structured(instructions, input_text, schema, heavy=heavy)

    result = run_pipeline(
        RetryBackend(),
        default_brief("Do standing desks improve productivity?"),
        out_root=tmp_path,
        status=lambda _: None,
    )
    plan_text = (result.run_dir / "plan.json").read_text(encoding="utf-8")
    freshness_text = (result.run_dir / "freshness.json").read_text(encoding="utf-8")
    assert "freshness_followup" in plan_text
    assert '"status": "verified"' in freshness_text
