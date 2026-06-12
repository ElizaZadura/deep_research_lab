"""The scoring engine is the trust mechanism - it gets the densest tests."""

import pytest

from claimledger.flags import PositiveSignal, RedFlag, YellowFlag
from claimledger.models import ClaimEvaluation, PublisherType, Source, SourceTier
from claimledger.scoring import (
    best_tier,
    compute_score,
    corroborating_domains,
    finalize_claim,
)


def make_source(sid="S1", domain="example.org", tier=SourceTier.SECONDARY) -> Source:
    return Source(
        id=sid, url=f"https://{domain}/x", title="t", domain=domain,
        publisher_type=PublisherType.NEWS, tier=tier, snippet="", query="q",
    )


def make_eval(red=(), yellow=(), positive=(), claim_id="C1") -> ClaimEvaluation:
    return ClaimEvaluation(
        claim_id=claim_id, red_flags=list(red), yellow_flags=list(yellow),
        positive_signals=list(positive), note="",
    )


class TestBestTier:
    def test_strongest_tier_wins(self):
        sources = [make_source(tier=SourceTier.OPINION), make_source("S2", tier=SourceTier.PRIMARY)]
        assert best_tier(sources) is SourceTier.PRIMARY

    def test_empty_defaults_to_opinion(self):
        assert best_tier([]) is SourceTier.OPINION


class TestCorroboration:
    def test_distinct_domains_counted(self):
        sources = [make_source("S1", "a.com"), make_source("S2", "b.com"), make_source("S3", "a.com")]
        assert corroborating_domains(sources) == 2


class TestComputeScore:
    def test_primary_with_positives_is_high(self):
        sources = [make_source(tier=SourceTier.PRIMARY)]
        ev = make_eval(positive=[PositiveSignal.PRIMARY_DATA, PositiveSignal.CLEAR_METHODOLOGY])
        confidence, b = compute_score(sources, ev, n_domains=1)
        assert confidence == "high"
        assert b.raw_score == 5  # 3 base + 2 positive

    def test_clean_secondary_is_medium(self):
        confidence, b = compute_score([make_source(tier=SourceTier.SECONDARY)], make_eval(), 1)
        assert confidence == "medium"
        assert b.raw_score == 2

    def test_vendor_with_red_flags_is_low(self):
        sources = [make_source(tier=SourceTier.VENDOR)]
        ev = make_eval(red=[RedFlag.SELF_SERVING, RedFlag.UNVERIFIABLE_NUMBER])
        confidence, b = compute_score(sources, ev, 1)
        assert confidence == "low"
        assert b.raw_score == 1 - 4

    def test_yellow_flags_drag_down(self):
        sources = [make_source(tier=SourceTier.SECONDARY)]
        ev = make_eval(yellow=[YellowFlag.OUTDATED, YellowFlag.SMALL_SAMPLE])
        confidence, _ = compute_score(sources, ev, 1)
        assert confidence == "low"  # 2 - 2 = 0

    def test_corroboration_bonus_applies(self):
        sources = [make_source("S1", "a.com"), make_source("S2", "b.com")]
        ev = make_eval(positive=[PositiveSignal.PRIMARY_DATA])
        confidence, b = compute_score(sources, ev, n_domains=2)
        assert b.corroboration_bonus == 2
        assert confidence == "high"  # 2 + 1 + 2 = 5

    def test_single_red_flag_caps_high_at_medium(self):
        # Without the cap this would be high: 3 + 3 + 2 - 2 = 6
        sources = [make_source(tier=SourceTier.PRIMARY)]
        ev = make_eval(
            red=[RedFlag.CIRCULAR_SOURCING],
            positive=[PositiveSignal.PRIMARY_DATA, PositiveSignal.CLEAR_METHODOLOGY,
                      PositiveSignal.NAMED_ACCOUNTABLE_SOURCE],
        )
        confidence, b = compute_score(sources, ev, n_domains=2)
        assert b.raw_score >= 5
        assert confidence == "medium"
        assert "red flag" in b.cap_applied

    def test_two_red_flags_force_low_despite_positives(self):
        sources = [make_source(tier=SourceTier.PRIMARY)]
        ev = make_eval(
            red=[RedFlag.SELF_SERVING, RedFlag.CIRCULAR_SOURCING],
            positive=list(p for p in PositiveSignal if p is not PositiveSignal.CORROBORATED),
        )
        confidence, b = compute_score(sources, ev, n_domains=3)
        assert confidence == "low"
        assert "red flags" in b.cap_applied

    def test_uncorroborated_opinion_caps_at_low(self):
        sources = [make_source(tier=SourceTier.OPINION)]
        ev = make_eval(positive=[PositiveSignal.NAMED_ACCOUNTABLE_SOURCE,
                                 PositiveSignal.CLEAR_METHODOLOGY])
        confidence, b = compute_score(sources, ev, n_domains=1)
        assert confidence == "low"
        assert "opinion" in b.cap_applied

    def test_evaluator_emitted_corroborated_is_ignored_in_arithmetic(self):
        sources = [make_source(tier=SourceTier.SECONDARY)]
        ev = make_eval(positive=[PositiveSignal.CORROBORATED])
        _, b = compute_score(sources, ev, n_domains=1)
        assert b.positive_points == 0
        assert b.corroboration_bonus == 0

    def test_breakdown_arithmetic_is_consistent(self):
        sources = [make_source(tier=SourceTier.VENDOR)]
        ev = make_eval(red=[RedFlag.SELF_SERVING], yellow=[YellowFlag.OUTDATED],
                       positive=[PositiveSignal.NAMED_ACCOUNTABLE_SOURCE])
        _, b = compute_score(sources, ev, n_domains=2)
        assert b.raw_score == (b.tier_base + b.positive_points + b.corroboration_bonus
                               - b.red_penalty - b.yellow_penalty)


class TestFinalizeClaim:
    def test_corroborated_signal_derived_from_domains(self):
        sources = [make_source("S1", "a.com"), make_source("S2", "b.com")]
        claim = finalize_claim("C1", "x", "e", sources, make_eval())
        assert PositiveSignal.CORROBORATED in claim.positive_signals
        assert claim.corroborating_domains == 2

    def test_corroborated_signal_stripped_when_single_domain(self):
        sources = [make_source("S1", "a.com")]
        ev = make_eval(positive=[PositiveSignal.CORROBORATED])
        claim = finalize_claim("C1", "x", "e", sources, ev)
        assert PositiveSignal.CORROBORATED not in claim.positive_signals

    def test_claim_carries_score_breakdown(self):
        claim = finalize_claim("C1", "x", "e", [make_source()], make_eval())
        assert claim.score is not None
        assert claim.confidence in ("high", "medium", "low")
