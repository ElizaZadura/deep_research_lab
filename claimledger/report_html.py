"""
Self-contained HTML trust report.

Pure code rendering (no LLM): the report narrative plus a trust dashboard -
confidence distribution, source-tier breakdown, and the full auditable claim
ledger with flag chips and the score arithmetic behind every rating.
"""

from __future__ import annotations

import html as htmllib
from datetime import datetime

import markdown as md

from .flags import FLAG_DEFINITIONS
from .models import (
    ClaimLedger,
    FreshnessAudit,
    LedgerClaim,
    ReportData,
    ResearchBrief,
    TemporalScope,
)

CONFIDENCE_COLORS = {"high": "#1a7f37", "medium": "#9a6700", "low": "#cf222e"}
TIER_LABELS = {
    "primary": "Primary", "secondary": "Secondary", "vendor": "Vendor",
    "opinion": "Opinion", "excluded": "Excluded",
}

CSS = """
:root { --ink:#1f2328; --muted:#59636e; --line:#d1d9e0; --bg:#ffffff; --soft:#f6f8fa; }
* { box-sizing: border-box; }
body { font-family: 'Segoe UI', system-ui, sans-serif; color: var(--ink); background: var(--bg);
       margin: 0; line-height: 1.55; }
.wrap { max-width: 880px; margin: 0 auto; padding: 32px 24px 80px; }
header { border-bottom: 2px solid var(--ink); padding-bottom: 16px; margin-bottom: 24px; }
header h1 { margin: 0 0 6px; font-size: 1.6rem; }
header .meta { color: var(--muted); font-size: .9rem; }
.summary { background: var(--soft); border-left: 4px solid var(--ink); padding: 14px 18px;
           margin: 20px 0; font-size: 1.02rem; }
.coverage { border: 1px solid var(--line); border-radius: 8px; padding: 12px 16px; margin: 18px 0; }
.coverage.verified { border-left: 5px solid #1a7f37; }
.coverage.partial { border-left: 5px solid #9a6700; }
.coverage.unverified { border-left: 5px solid #cf222e; }
.coverage strong { text-transform: uppercase; font-size: .78rem; letter-spacing: .05em; }
.coverage .detail { color: var(--muted); font-size: .9rem; margin-top: 4px; }
.dashboard { display: flex; gap: 24px; flex-wrap: wrap; margin: 24px 0; }
.panel { border: 1px solid var(--line); border-radius: 8px; padding: 14px 18px; flex: 1; min-width: 240px; }
.panel h3 { margin: 0 0 10px; font-size: .82rem; text-transform: uppercase; letter-spacing: .06em;
            color: var(--muted); }
.bar-row { display: flex; align-items: center; gap: 8px; margin: 6px 0; font-size: .9rem; }
.bar-row .label { width: 80px; }
.bar-row .bar { height: 12px; border-radius: 3px; }
.bar-row .count { color: var(--muted); }
.report { margin: 32px 0; }
.report h1 { font-size: 1.35rem; border-bottom: 1px solid var(--line); padding-bottom: 8px; }
.report h2 { font-size: 1.12rem; margin-top: 28px; }
.cref { font-size: .78rem; font-weight: 600; padding: 1px 5px; border-radius: 4px;
        background: var(--soft); border: 1px solid var(--line); white-space: nowrap; }
.ledger { margin-top: 40px; }
.ledger > h2 { border-bottom: 2px solid var(--ink); padding-bottom: 8px; }
.claim { border: 1px solid var(--line); border-radius: 8px; margin: 14px 0; padding: 14px 18px; }
.claim .head { display: flex; gap: 10px; align-items: baseline; }
.claim .cid { font-weight: 700; color: var(--muted); }
.claim .text { font-weight: 600; }
.badge { font-size: .75rem; font-weight: 700; padding: 2px 9px; border-radius: 999px; color: #fff;
         text-transform: uppercase; letter-spacing: .04em; white-space: nowrap; margin-left: auto; }
.evidence { color: var(--muted); font-style: italic; margin: 8px 0; font-size: .92rem; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; margin: 8px 0; }
.chip { font-size: .78rem; padding: 2px 9px; border-radius: 999px; border: 1px solid; cursor: help; }
.chip.red { color: #cf222e; border-color: #cf222e; background: #fff1f0; }
.chip.yellow { color: #9a6700; border-color: #d4a72c; background: #fff8e5; }
.chip.pos { color: #1a7f37; border-color: #1a7f37; background: #efffe5; }
.srcs { font-size: .85rem; color: var(--muted); margin-top: 6px; }
.srcs a { color: #0969da; text-decoration: none; }
details.score { margin-top: 8px; font-size: .85rem; color: var(--muted); }
details.score summary { cursor: pointer; }
.score-math { background: var(--soft); padding: 8px 12px; border-radius: 6px; margin-top: 6px;
              font-family: Consolas, monospace; font-size: .82rem; white-space: pre; }
.lists { display: flex; gap: 24px; flex-wrap: wrap; margin-top: 32px; }
.lists .panel ul { margin: 0; padding-left: 18px; font-size: .92rem; }
.lists .panel li { margin: 6px 0; }
footer { margin-top: 48px; color: var(--muted); font-size: .82rem; border-top: 1px solid var(--line);
         padding-top: 12px; }
"""


def _esc(text: str) -> str:
    return htmllib.escape(text, quote=True)


def _bar_chart(counts: dict[str, int], colors: dict[str, str]) -> str:
    total = max(sum(counts.values()), 1)
    rows = []
    for label, n in counts.items():
        width = int(160 * n / total)
        color = colors.get(label, "#59636e")
        rows.append(
            f'<div class="bar-row"><span class="label">{_esc(label.title())}</span>'
            f'<span class="bar" style="width:{max(width, 2)}px;background:{color}"></span>'
            f'<span class="count">{n}</span></div>'
        )
    return "".join(rows)


def _chip(value: str, kind: str) -> str:
    definition = FLAG_DEFINITIONS.get(value, "")
    return f'<span class="chip {kind}" title="{_esc(definition)}">{_esc(value)}</span>'


def _claim_card(c: LedgerClaim) -> str:
    color = CONFIDENCE_COLORS[c.confidence]
    chips = (
        [_chip(f.value, "red") for f in c.red_flags]
        + [_chip(f.value, "yellow") for f in c.yellow_flags]
        + [_chip(f.value, "pos") for f in c.positive_signals]
    )
    srcs = " &middot; ".join(
        f'<a href="{_esc(s.url)}" title="{_esc(s.title)}">{_esc(s.domain)}</a>'
        f' <small>({s.tier.value}; '
        f'{_esc(str(s.updated_at or s.published_at or "date unknown"))}; '
        f'retrieved {_esc(s.retrieved_at.date().isoformat() if s.retrieved_at else "unknown")})</small>'
        for s in c.sources
    )
    score_html = ""
    if c.score:
        s = c.score
        cap = f"\ncap     : {s.cap_applied}" if s.cap_applied else ""
        score_html = (
            '<details class="score"><summary>How this rating was computed</summary>'
            f'<div class="score-math">tier base        : +{s.tier_base}\n'
            f'positive signals : +{s.positive_points}\n'
            f'corroboration    : +{s.corroboration_bonus}\n'
            f'red flags        : -{s.red_penalty}\n'
            f'yellow flags     : -{s.yellow_penalty}\n'
            f'raw score        : {s.raw_score}{cap}</div></details>'
        )
    note = f'<div class="evidence">Note: {_esc(c.note)}</div>' if c.note else ""
    return (
        f'<div class="claim" id="{c.id}">'
        f'<div class="head"><span class="cid">{c.id}</span>'
        f'<span class="text">{_esc(c.claim)}</span>'
        f'<span class="badge" style="background:{color}">{c.confidence}</span></div>'
        f'<div class="evidence">&ldquo;{_esc(c.evidence)}&rdquo;</div>'
        f'<div class="chips">{"".join(chips)}</div>'
        f'{note}'
        f'<div class="srcs">Sources: {srcs} &middot; {c.corroborating_domains} independent domain(s)</div>'
        f'{score_html}'
        f'</div>'
    )


def render_html(
    brief: ResearchBrief,
    ledger: ClaimLedger,
    report: ReportData,
    generated: datetime | None = None,
    temporal_scope: TemporalScope | None = None,
    freshness_audit: FreshnessAudit | None = None,
) -> str:
    generated = generated or datetime.now()

    confidence_counts = {lvl: len(ledger.by_confidence(lvl)) for lvl in ("high", "medium", "low")}
    tier_counts: dict[str, int] = {}
    for c in ledger.claims:
        for s in c.sources:
            tier_counts[s.tier.value] = tier_counts.get(s.tier.value, 0) + 1
    tier_colors = {"primary": "#1a7f37", "secondary": "#0969da", "vendor": "#9a6700", "opinion": "#cf222e"}

    body_html = md.markdown(report.markdown_report)
    # Make [C#] references in the narrative clickable anchors into the ledger.
    import re
    body_html = re.sub(r"\[(C\d+)\]", r'<a class="cref" href="#\1">\1</a>', body_html)

    conflicts = "".join(f"<li>{_esc(x)}</li>" for x in ledger.conflicts) or "<li>None noted</li>"
    gaps = "".join(f"<li>{_esc(x)}</li>" for x in ledger.gaps) or "<li>None noted</li>"
    followups = "".join(f"<li>{_esc(x)}</li>" for x in report.follow_up_questions) or "<li>None</li>"
    cards = "".join(_claim_card(c) for c in ledger.claims)
    coverage_html = ""
    if temporal_scope and freshness_audit:
        through = (
            freshness_audit.coverage_through.isoformat()
            if freshness_audit.coverage_through else "not established"
        )
        gaps_text = (
            " ".join(freshness_audit.unresolved_temporal_gaps)
            if freshness_audit.unresolved_temporal_gaps
            else "No material temporal gap was identified."
        )
        coverage_html = (
            f'<div class="coverage {freshness_audit.status}">'
            f'<strong>Temporal coverage: {_esc(freshness_audit.status)}</strong>'
            f'<div class="detail">Research cutoff: '
            f'{_esc(temporal_scope.as_of_date.isoformat())} &middot; '
            f'Sensitivity: {_esc(temporal_scope.sensitivity)} &middot; '
            f'Defensible coverage through: {_esc(through)}.<br>'
            f'{_esc(freshness_audit.rationale)} {_esc(gaps_text)}</div></div>'
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(brief.topic)} - Trust Report</title>
<style>{CSS}</style>
</head>
<body>
<div class="wrap">
<header>
  <h1>{_esc(brief.topic)}</h1>
  <div class="meta">Angle: {_esc(brief.desired_angle)} &middot; Use: {_esc(brief.intended_use)}
   &middot; Scope: {_esc(brief.scope_constraints)} &middot; Generated {generated.strftime("%Y-%m-%d %H:%M")}</div>
</header>

<div class="summary">{_esc(report.short_summary)}</div>
{coverage_html}

<div class="dashboard">
  <div class="panel"><h3>Claim confidence (computed)</h3>{_bar_chart(confidence_counts, CONFIDENCE_COLORS)}</div>
  <div class="panel"><h3>Source tiers behind claims</h3>{_bar_chart(tier_counts, tier_colors)}</div>
</div>

<div class="report">{body_html}</div>

<div class="ledger">
  <h2>Claim Ledger</h2>
  <p style="color:var(--muted);font-size:.9rem">Every factual statement in the report maps to a claim
  below. Confidence is computed from observable signals (hover a flag for its definition) -
  expand any claim to see the arithmetic.</p>
  {cards}
</div>

<div class="lists">
  <div class="panel"><h3>Conflicts</h3><ul>{conflicts}</ul></div>
  <div class="panel"><h3>Gaps</h3><ul>{gaps}</ul></div>
  <div class="panel"><h3>Further research</h3><ul>{followups}</ul></div>
</div>

<footer>Generated by claimledger - confidence ratings are computed from flagged evidence signals,
never assigned by a model. Low-confidence claims appear only as unverified claims.</footer>
</div>
</body>
</html>"""
