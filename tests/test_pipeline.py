"""End-to-end pipeline test on the mock backend - verifies orchestration,
ledger assembly, fossil logging, and report rendering without any API."""

import json

from claimledger.llm import MockBackend
from claimledger.pipeline import run_pipeline
from claimledger.steps.intake import default_brief


def test_full_mock_run(tmp_path):
    backend = MockBackend()
    brief = default_brief("Do standing desks measurably improve office worker productivity?")

    statuses: list[str] = []
    result = run_pipeline(backend, brief, out_root=tmp_path, status=statuses.append)

    # Ledger structure
    assert len(result.ledger.claims) == 5
    assert all(c.confidence in ("high", "medium", "low") for c in result.ledger.claims)
    assert all(c.score is not None for c in result.ledger.claims)
    assert result.ledger.conflicts and result.ledger.gaps

    # The trust mechanism worked: the vendor 46% claim must score low,
    # the RCT claim must score high.
    by_text = {c.claim: c for c in result.ledger.claims}
    rct = next(c for t, c in by_text.items() if "82 minutes" in t)
    vendor = next(c for t, c in by_text.items() if "46%" in t)
    assert rct.confidence == "high"
    assert vendor.confidence == "low"
    assert vendor.score.cap_applied  # red flags forced the cap

    # Fossil log completeness
    run_dir = result.run_dir
    for artifact in (
        "brief.json", "run_context.json", "plan.json", "search_trace.json",
        "sources.json", "source_metadata.json", "freshness.json",
        "extraction.json", "ledger.json", "report.json", "report.md",
        "report.html", "meta.json",
    ):
        assert (run_dir / artifact).exists(), f"missing {artifact}"

    meta = json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))
    assert meta["counts"]["claims"] == 5
    assert meta["backend"] == "MockBackend"
    assert meta["temporal_coverage"]["status"] == "verified"
    assert meta["counts"]["queries_discovery"] >= 1

    # HTML report carries the dashboard and the ledger
    html = (run_dir / "report.html").read_text(encoding="utf-8")
    assert "Claim Ledger" in html
    assert "self_serving" in html          # flag chip rendered
    assert 'href="#C1"' in html            # [C1] reference linked into ledger
    assert "How this rating was computed" in html
    assert "Temporal coverage: verified" in html


def test_pipeline_raises_without_sources(tmp_path):
    class NoSourceBackend(MockBackend):
        def web_search(self, query, **kwargs):
            from claimledger.llm import SearchOutcome
            return SearchOutcome(text="nothing", citations=[])

    import pytest
    with pytest.raises(RuntimeError, match="No sources"):
        run_pipeline(NoSourceBackend(), default_brief("x"), out_root=tmp_path,
                     status=lambda _: None)
