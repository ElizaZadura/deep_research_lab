# claimledger — Trust-Aware Deep Research (v2)

A research pipeline that doesn't just attach sources — it **interrogates** them.
Every factual assertion enters a claim ledger, gets flagged for observable
evidence signals, and receives a confidence rating **computed from those signals**,
never guessed by a model. The final report is constrained to the ledger, and low
confidence claims can only appear as "claims that did not survive scrutiny".

## Quick start

```bash
# one-time setup
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt
copy .env.example .env        # then paste a valid OPENAI_API_KEY into .env

# offline demo (no API key needed) — canned fixtures, full pipeline
.venv/Scripts/python -m claimledger --demo

# real research run (interactive intake: 3 scoping questions)
.venv/Scripts/python -m claimledger "your research topic"

# non-interactive, smaller budget
.venv/Scripts/python -m claimledger "your topic" --no-intake --max-queries 4

# tests (45, all offline)
.venv/Scripts/python -m pytest tests/ -q
```

Each run writes a fossil log to `runs/<timestamp>/`:
`brief.json → plan.json → sources.json → extraction.json → ledger.json → report.md / report.html / meta.json`
— every claim in every report can be traced back to the raw evidence that produced it.
**`report.html`** is the deliverable: narrative + trust dashboard + auditable ledger.

## How it works

```text
Topic
  ↓  intake       3 clarifying questions → locked ResearchBrief
  ↓  planner      query plan + source policy (always includes a "find the claims
  ↓               that need scrutiny" query — dubious claims are collected, not avoided)
  ↓  searcher     OpenAI Responses API web_search → REAL url citations →
  ↓               Source objects classified by code (publisher type → tier)
  ↓  extractor    claims + verbatim evidence + supporting source ids
  ↓               (extraction is separated from interpretation; no judging here)
  ↓  evaluator    interrogates each claim's evidence → flags from a FIXED vocabulary
  ↓  scoring.py   confidence COMPUTED: tier base + positives + corroboration
  ↓               − red/yellow penalties, with hard caps  (pure code, unit-tested)
  ↓  writer       report constrained to the ledger; [C#] reference on every fact
  ↓  report_html  self-contained HTML: dashboard, flag chips, score arithmetic
```

### The flag vocabulary (`flags.py`)

| Red flags (−2 each) | Yellow flags (−1 each) | Positive signals (+1 each) |
|---|---|---|
| no_primary_source | small_sample | primary_data |
| vague_attribution | no_independent_replication | independent_verification |
| self_serving | outdated | clear_methodology |
| unverifiable_number | overgeneralized | named_accountable_source |
| circular_sourcing | speculative | corroborated *(code-derived)* |

`corroborated` is never assigned by the evaluator — it's derived in code from
the ledger (2+ independent domains supporting the same claim).

### Scoring (`scoring.py`)

```text
raw = tier_base(primary 3 / secondary 2 / vendor 1 / opinion 0)
    + 1·positives + 2·(corroborated) − 2·reds − 1·yellows
high ≥ 5   medium ≥ 2   low < 2

Hard caps: any red flag → max medium · 2+ red flags → low
           uncorroborated opinion-tier source → low
```

The full arithmetic ships with every claim (`ScoreBreakdown`) and is expandable
in the HTML report — "false confidence" is always auditable.

### Source quality ladder (`sources.py`)

PRIMARY (gov/academic) → SECONDARY (reputable news, reference) → VENDOR
(company material, labeled) → OPINION (blogs, framing only) → EXCLUDED
(social media, dropped at collection time). Unknown domains default to VENDOR —
conservative, never guessed upward.

## Design decisions vs. v1 (in `legacy_v1/`)

- **Real citations.** v1's search executor returned placeholder `search://` URLs, so
  all tier inference ran on fabricated data. v2 uses the Responses API `web_search`
  tool and builds sources only from actual `url_citation` annotations.
- **Confidence is computed, not vibes.** v1 asked the synthesizer to "be conservative".
  v2's evaluator only emits flags from a closed vocabulary; arithmetic does the rest.
- **Mock backend.** The whole pipeline runs offline (`--demo`), so orchestration,
  scoring, and rendering are testable without burning tokens.
- **Email dropped.** No SendGrid dependency; the HTML report is the deliverable.

## Configuration

- `OPENAI_API_KEY` — required for live runs (in `.env` or the environment).
- `CLAIMLEDGER_MODEL_LIGHT` (default `gpt-4o-mini`) — intake, planning, search.
- `CLAIMLEDGER_MODEL_HEAVY` (default `gpt-4o`) — extraction, evaluation, writing.
