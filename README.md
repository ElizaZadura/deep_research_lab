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

# allow up to three extra searches when temporal coverage initially fails
.venv/Scripts/python -m claimledger "your topic" --max-freshness-followups 3

# tests (51, all offline)
.venv/Scripts/python -m pytest tests/ -q
```

Each run writes a fossil log to `runs/<timestamp>/`:
`brief.json → run_context.json → plan.json → search_trace.json → sources.json →`
`source_metadata.json → freshness.json → extraction.json → ledger.json → report.md / report.html / meta.json`
— every claim in every report can be traced back to the raw evidence that produced it.
**`report.html`** is the deliverable: narrative + trust dashboard + auditable ledger.

## How it works

```text
Topic
  ↓  intake       3 clarifying questions → locked ResearchBrief
  ↓  discovery    classify temporal sensitivity → version-agnostic live searches
  ↓               establish the current landscape before naming current entities
  ↓  planner      targeted evidence plan grounded in discovery results
  ↓  searcher     Responses API web_search → citation-local evidence spans →
  ↓               Source objects classified by code (publisher type → tier)
  ↓  temporal     record explicit source dates → audit coverage through run date
  ↓               → run bounded freshness follow-ups if current state is unresolved
  ↓  extractor    claims + verbatim evidence + supporting source ids
  ↓               (extraction is separated from interpretation; no judging here)
  ↓  evaluator    interrogates each claim's evidence → flags from a FIXED vocabulary
  ↓  scoring.py   confidence COMPUTED: tier base + positives + corroboration
  ↓               − red/yellow penalties, with hard caps  (pure code, unit-tested)
  ↓  writer       report constrained to the ledger; [C#] reference on every fact
  ↓  report_html  self-contained HTML: dashboard, flag chips, score arithmetic
```

### Temporal coverage and freshness

Every run has an inclusive `as_of_date` captured once at startup. The date is
passed explicitly to planning, web search, source-date extraction, evidence
evaluation, and report writing; no stage relies on a model knowing today's date.

The pipeline separates two ideas that are often conflated:

- **Current-state verification** — required for rapidly changing topics such as
  AI models, software, products, prices, laws, and active office holders.
- **Evidence age** — older primary evidence is not penalized merely for age when
  it still supports a durable historical or empirical finding.

Search is two-pass. The first pass discovers the current landscape without
anchoring on versions remembered by the planning model. The second pass builds
targeted queries from those live results. A temporal auditor then returns
`verified`, `partial`, or `unverified`; incomplete coverage triggers up to two
focused follow-up searches by default. The HTML report displays the cutoff,
sensitivity, audit status, and defensible coverage date prominently.

`search_trace.json` records both cited URLs and the complete consulted URL list
returned by web search. Only cited, citation-local material enters `sources.json`
and claim extraction, preventing one source from inheriting statements that
belonged to a different citation in the same search answer.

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
- `CLAIMLEDGER_MODEL_LIGHT` (default `gpt-5.6-terra`) — intake, planning,
  source-date extraction, and freshness auditing.
- `CLAIMLEDGER_MODEL_SEARCH` (default `gpt-5.6-terra`) — agentic web search.
- `CLAIMLEDGER_MODEL_HEAVY` (default `gpt-5.6-sol`) — claim extraction,
  evidence evaluation, and report writing.

Existing environment overrides continue to win. Remove or update older
`CLAIMLEDGER_MODEL_*` values in a local `.env` if you want these defaults.
