# Core Direction (What You're Building)

Combine:
- Existing **agentic research pipeline (v1)**
- A structured **claims ledger**
- A **source quality / misinformation filter (Tyson-inspired)**

Goal:
→ Not just generate summaries
→ But expose **how trustworthy the output actually is**

---

# Current System (v1 Snapshot)

Produces:
- Executive summary
- Key findings
- Details
- Claim ledger (basic)

Weakness:
- All claims default to **low confidence**
- Source quality is shallow ("vendor", "case study")
- No real *reasoning about trust*

---

# Key Upgrade (v2 Direction)

Shift from:
> "Attach sources"

To:
> "Interrogate sources"

Add layer:
- Why should this claim be trusted?
- What signals suggest it *shouldn't*?

---

# Source Evaluation Layer (Tyson-inspired)

## Red Flags (hard penalties)
- No primary source
- Vague attribution ("experts say")
- Vendor/self-serving claims
- No numbers / unverifiable stats
- Circular referencing

## Yellow Flags (soft penalties)
- Small sample / anecdotal
- No independent replication
- Outdated data
- Overgeneralization

## Positive Signals
- Primary data
- Independent verification
- Clear methodology
- Multiple agreeing sources

---

# Updated Claim Ledger (Target Shape)

Each claim becomes:

- Claim
- Evidence
- Source
- Signals:
  - red_flags[]
  - yellow_flags[]
  - positive_signals[]
- Confidence (derived, not guessed)
- Notes

Key change:
→ Confidence is **computed from signals**, not hand-waved

---

# Architecture Direction

## Agents (minimal set)

1. Researcher
   - Gathers sources

2. Extractor
   - Pulls claims + evidence

3. Evaluator (new critical piece)
   - Applies flag system
   - Outputs structured signals

4. Summarizer
   - Writes report using evaluated claims

---

# Link to Your Probe Work (Important)

This aligns directly with your **probes v2 philosophy**:

From probes:
- Separate **extraction** from **interpretation** fileciteturn19file11
- Use structured observer signals fileciteturn19file12

Mapping:
- Extractor → extraction
- Evaluator → observer pass
- Ledger → deterministic tagging

This is the same pattern, applied to *knowledge quality* instead of *model behavior*

---

# Logging / Infrastructure (Already Strong)

Your scripts:
- `run-one.sh` → single-pass fossil logging fileciteturn19file2
- `run-one-seq.sh` → staged execution + logging fileciteturn19file3

Implication:
→ You already have a **perfect backbone for evaluation experiments**
→ Just extend logs with:
  - claim signals
  - flag counts

---

# Marker System (Reuse Opportunity)

Your marker vocabulary fileciteturn19file4 can extend to:

- [weak evidence]
- [vendor bias]
- [overclaim]
- [no replication]

Same philosophy:
→ Tag observable behavior, not conclusions

---

# Fluency Trap (Why This Matters)

From your notes:
- Fluency ≠ truth fileciteturn19file1

This project directly counters that:
- Smooth output no longer passes
- Claims must survive **pressure**

---

# Minimal Next Step (Don’t Overbuild)

1. Extract your existing project into its own repo
2. Add ONLY:
   - evaluator agent
   - flag schema (red/yellow/positive)
3. Modify claim ledger structure

Stop there.

---

# What This Becomes (If It Works)

Not a summarizer.

A system that:
→ Surfaces **where reality is weak, not just what it says**
→ Makes “false confidence” visible

That’s actually interesting.