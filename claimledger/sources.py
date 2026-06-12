"""
Source classification: domain -> publisher type -> quality tier.

Pure functions, fully unit-testable, no LLM involvement. Classification is
deliberately conservative: unknown domains default to VENDOR (labeled,
low base trust) rather than being guessed upward.
"""

from urllib.parse import urlparse

from .models import PublisherType, SourceTier

# Exact registrable domains (matched as the domain itself or a subdomain of it)
ACADEMIC_DOMAINS = {
    "arxiv.org", "nature.com", "science.org", "sciencedirect.com",
    "springer.com", "wiley.com", "jstor.org", "ieee.org", "acm.org",
    "pubmed.ncbi.nlm.nih.gov", "ncbi.nlm.nih.gov", "scholar.google.com",
    "plos.org", "pnas.org", "cell.com", "thelancet.com", "bmj.com",
    "nejm.org", "ssrn.com", "biorxiv.org", "medrxiv.org", "osf.io",
}

GOVERNMENT_DOMAINS = {
    "europa.eu", "who.int", "un.org", "oecd.org", "imf.org",
    "worldbank.org", "ecb.europa.eu", "bis.org",
    "gov.uk", "gov.au", "gov.ca", "gc.ca", "bund.de", "gov.pl",
}

NEWS_DOMAINS = {
    "reuters.com", "apnews.com", "bbc.com", "bbc.co.uk", "nytimes.com",
    "wsj.com", "economist.com", "ft.com", "bloomberg.com",
    "theguardian.com", "washingtonpost.com", "npr.org", "axios.com",
    "politico.com", "politico.eu", "techcrunch.com", "arstechnica.com",
    "wired.com", "theverge.com", "zdnet.com", "spectrum.ieee.org",
}

REFERENCE_DOMAINS = {
    "wikipedia.org", "britannica.com", "iso.org", "nist.gov", "ietf.org",
    "w3.org",
}

BLOG_DOMAINS = {
    "medium.com", "substack.com", "dev.to", "hashnode.com", "blogspot.com",
    "wordpress.com", "ghost.io",
}

SOCIAL_DOMAINS = {
    "twitter.com", "x.com", "facebook.com", "instagram.com", "tiktok.com",
    "reddit.com", "threads.net", "linkedin.com", "youtube.com", "quora.com",
    "news.ycombinator.com",
}

# TLD suffixes checked against the end of the hostname
GOVERNMENT_SUFFIXES = (".gov", ".mil")
ACADEMIC_SUFFIXES = (".edu", ".ac.uk", ".edu.au", ".ac.jp")


def extract_domain(url: str) -> str:
    """Registrable-ish domain: hostname minus a leading 'www.'."""
    try:
        host = (urlparse(url).netloc or "").lower().split(":")[0]
    except ValueError:
        return ""
    return host.removeprefix("www.")


def _matches(domain: str, known: set[str]) -> bool:
    """True if domain IS a known domain or a subdomain of one."""
    return any(domain == k or domain.endswith("." + k) for k in known)


def _has_suffix(domain: str, suffixes: tuple[str, ...]) -> bool:
    """True if the hostname ends with a TLD suffix, or contains it as an
    internal label boundary (e.g. cdc.gov, gov.uk-style 'x.gov.uk')."""
    for s in suffixes:
        if domain.endswith(s) or (s + ".") in domain:
            return True
    return False


def infer_publisher_type(url: str) -> PublisherType:
    domain = extract_domain(url)
    if not domain:
        return PublisherType.UNKNOWN

    if _matches(domain, SOCIAL_DOMAINS):
        return PublisherType.SOCIAL
    if _has_suffix(domain, GOVERNMENT_SUFFIXES) or _matches(domain, GOVERNMENT_DOMAINS):
        return PublisherType.GOVERNMENT
    if _has_suffix(domain, ACADEMIC_SUFFIXES) or _matches(domain, ACADEMIC_DOMAINS):
        return PublisherType.ACADEMIC
    if _matches(domain, REFERENCE_DOMAINS):
        return PublisherType.REFERENCE
    if _matches(domain, NEWS_DOMAINS):
        return PublisherType.NEWS
    if _matches(domain, BLOG_DOMAINS) or domain.startswith("blog."):
        return PublisherType.BLOG
    return PublisherType.VENDOR


PUBLISHER_TIER: dict[PublisherType, SourceTier] = {
    PublisherType.GOVERNMENT: SourceTier.PRIMARY,
    PublisherType.ACADEMIC: SourceTier.PRIMARY,
    PublisherType.NEWS: SourceTier.SECONDARY,
    PublisherType.REFERENCE: SourceTier.SECONDARY,
    PublisherType.VENDOR: SourceTier.VENDOR,
    PublisherType.UNKNOWN: SourceTier.VENDOR,
    PublisherType.BLOG: SourceTier.OPINION,
    PublisherType.SOCIAL: SourceTier.EXCLUDED,
}


def infer_tier(url: str) -> SourceTier:
    return PUBLISHER_TIER[infer_publisher_type(url)]
