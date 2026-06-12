"""Source classification: the input-contamination filter."""

import pytest

from claimledger.models import PublisherType, SourceTier
from claimledger.sources import extract_domain, infer_publisher_type, infer_tier


class TestExtractDomain:
    @pytest.mark.parametrize("url,expected", [
        ("https://www.bmj.com/content/363", "bmj.com"),
        ("https://le.ac.uk/news/2018", "le.ac.uk"),
        ("http://example.com:8080/x", "example.com"),
        ("not a url", ""),
    ])
    def test_extraction(self, url, expected):
        assert extract_domain(url) == expected


class TestPublisherType:
    @pytest.mark.parametrize("url,expected", [
        ("https://www.cdc.gov/data", PublisherType.GOVERNMENT),
        ("https://www.gov.uk/guidance/x", PublisherType.GOVERNMENT),
        ("https://ec.europa.eu/report", PublisherType.GOVERNMENT),
        ("https://arxiv.org/abs/2401.1", PublisherType.ACADEMIC),
        ("https://www.nature.com/articles/x", PublisherType.ACADEMIC),
        ("https://le.ac.uk/news", PublisherType.ACADEMIC),
        ("https://med.stanford.edu/news", PublisherType.ACADEMIC),
        ("https://www.reuters.com/business", PublisherType.NEWS),
        ("https://en.wikipedia.org/wiki/X", PublisherType.REFERENCE),
        ("https://someco.medium.com/post", PublisherType.BLOG),
        ("https://blog.someco.com/post", PublisherType.BLOG),
        ("https://x.com/user/status/1", PublisherType.SOCIAL),
        ("https://www.reddit.com/r/x", PublisherType.SOCIAL),
        ("https://www.upliftdesk.example/page", PublisherType.VENDOR),
    ])
    def test_classification(self, url, expected):
        assert infer_publisher_type(url) == expected

    def test_gov_substring_does_not_fool_classifier(self):
        # v1 bug: ".gov" in domain matched fake domains like mygov-news.com
        assert infer_publisher_type("https://mygov-news.com/x") == PublisherType.VENDOR
        assert infer_publisher_type("https://governance.io/x") == PublisherType.VENDOR

    def test_social_subdomain_still_excluded(self):
        assert infer_publisher_type("https://mobile.twitter.com/x") == PublisherType.SOCIAL


class TestTier:
    @pytest.mark.parametrize("url,expected", [
        ("https://www.cdc.gov/x", SourceTier.PRIMARY),
        ("https://arxiv.org/abs/1", SourceTier.PRIMARY),
        ("https://www.bbc.com/news/x", SourceTier.SECONDARY),
        ("https://en.wikipedia.org/wiki/X", SourceTier.SECONDARY),
        ("https://acme-widgets.com/why-us", SourceTier.VENDOR),
        ("https://someone.substack.com/p/x", SourceTier.OPINION),
        ("https://www.tiktok.com/@u/video/1", SourceTier.EXCLUDED),
    ])
    def test_tier_ladder(self, url, expected):
        assert infer_tier(url) == expected
