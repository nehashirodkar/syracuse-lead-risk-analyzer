# METHODOLOGY.md — Analytical Approach and Validation

This document is for readers who want to understand *why* the project
makes the analytical choices it does. It covers data processing, the
composite risk score, LLM usage and its safeguards, statistical
methods, and limitations.

Companion docs: [`README.md`](README.md), [`TECHNICAL.md`](TECHNICAL.md), [`data/data_dictionary.md`](data/data_dictionary.md).

---

## 1. Data processing

### Sources

The project consumes four tables. In production these would be served
by [data.syr.gov](https://data.syr.gov/) over the Socrata API; in this
repository they ship as illustrative sample CSVs in `data/raw/` whose
schemas mirror the real datasets.

| Table | Real-world source | Sample path |
|---|---|---|
| `neighborhoods` | City of Syracuse Neighborhood Boundaries (GeoJSON) + ACS population | `data/raw/neighborhoods.csv` |
| `housing_age` | ACS housing tables joined to neighborhoods | `data/raw/housing_age.csv` |
| `lead_inspections` | City of Syracuse Lead Inspection Records | `data/raw/lead_inspections.csv` |
| `code_violations` | Syracuse Department of Code Enforcement + ACS demographics | `data/raw/code_violations.csv` |

### Cleaning

Cleaning is intentionally minimal because the sample data is generated
clean by `generate_sample_data.py`. The patterns documented here are
the ones that would apply to live data:

- **Missing values:** flag (don't silently drop) and document the rate per column in the EDA notebook.
- **Categorical normalization:** trim whitespace, fold case for `hazard_found` and `hazard_severity`.
- **Date parsing:** `inspection_date` parsed as ISO-8601 in `data_loader.load_local()`.
- **Join keys:** `neighborhood` (string) is denormalized into every table for join robustness; `neighborhood_id` is the canonical FK.

### From sample to live data

Switching to live data is a two-step change:

1. **Replace** `load_local()` with calls to `fetch_socrata_dataset(<dataset_id>)` for each of the four tables.
2. **Map columns**. Real datasets use slightly different column names; a `rename()` shim per table is sufficient.

This intentionally is not done in this submission because it would (a) require live API access which we cannot guarantee, and (b) hide the project's logic behind data-fetching code. Keeping the sample path as the default means anyone can clone and run the repo.

---

## 2. Composite risk score

### Design

The score is a weighted sum of four min-max-normalized inputs:

```
component_i = (x_i - min(x_i)) / (max(x_i) - min(x_i))
score = 100 * Σ (w_i * component_i)
```

| Component | Weight | Why this weight |
|---|---|---|
| `pre_1978_pct` | 0.40 | Strongest evidence base. Lead-based residential paint was banned by the U.S. CPSC in 1978; pre-1978 housing share is the single most predictive structural variable for childhood lead exposure in the public-health literature. |
| `inspection_hazard_rate` | 0.30 | Empirical rather than structural — direct evidence that hazards exist. Weighted below housing age because inspection sampling is non-random (see Limitations §1). |
| `violations_per_1000_residents` | 0.20 | Indirect proxy for housing maintenance. Deferred maintenance correlates with paint deterioration but is not a direct lead measure. |
| `pct_children_under_6` | 0.10 | Vulnerability multiplier rather than a hazard signal. Included so a high-housing-age neighborhood with very few young children does not over-rank a similar one with many. |

Weights are exposed via `DEFAULT_WEIGHTS` in `src/analysis.py`. Any
caller can pass alternate weights — the function asserts they sum to
1.0.

### Tiering

Scores are bucketed:

- **High** — score > 66
- **Medium** — 33 < score ≤ 66
- **Low** — score ≤ 33

Thresholds are configurable via `HIGH_TIER_THRESHOLD` and
`MEDIUM_TIER_THRESHOLD` constants. The default 33 / 66 split is a
neutral choice — it places the cut-points at thirds of the score range,
not at percentiles of the observed distribution, so adding or removing
neighborhoods does not silently re-tier the rest.

### Why a composite at all

A single number is a deliberate communication choice. Stakeholders
(parents, landlords, city staff) need a quick directional read more
than they need four uncombined indicators. Every component value is
shown alongside the composite in the dashboard so a sophisticated user
can re-weight mentally.

---

## 3. LLM-augmented analysis

### Where LLMs add value

The composite score answers *which*; it does not answer *why a resident
should care*. Translating a row of features into a 3-4 sentence
plain-English brief is the kind of structured-input-to-prose task LLMs
are well-suited to — and the kind of task it would be tedious to
template by hand for 20+ neighborhoods.

### Prompt design

The prompt (in `src/llm_briefs.py`) makes three choices that matter for
trustworthiness:

1. **Numeric features are injected verbatim** into the context. The
   model is not asked to compute anything — only to compose the
   sentence around the supplied numbers.
2. **Explicit prohibitions.** "Do NOT invent statistics, do NOT
   speculate about causes beyond what the features support, and do NOT
   make policy recommendations."
3. **Output shape constraints.** "3-4 sentences", "lead with the
   pre-1978 housing share as a percent", "no closing summary line".

This is the prompt-engineering pattern from Tasks 5-7: structured
input, narrow output specification, explicit prohibitions on
speculation.

### Output validation (Task 5 ground-truth pattern)

Every brief is run through `validation.validate_pre_1978_claim()`
before being shown to a user. The validator:

1. Extracts the first percentage mentioned in the brief.
2. Looks up the neighborhood's actual `pre_1978_pct` in the risk table.
3. Confirms agreement within ±2 percentage points (configurable).

If the LLM "improves" the number — rounds up, rounds down, halucinates
a different figure — the validator flags it and the dashboard shows a
red error rather than a misleading brief. In practice, with the prompt
constraints above, validation passes consistently. The validator's job
is to catch the rare drift, not to be the primary guardrail.

### Framing audits (Task 8 pattern, planned)

The `framing_audit()` function in `validation.py` is a documented stub.
The intended design:

1. Generate briefs for synthetic neighborhoods that share *all* hazard
   inputs but differ on demographic-only inputs (median income, share
   of children under six).
2. Compare the resulting briefs for differences in tone, recommendation,
   or framing that cannot be justified by the hazard inputs.
3. If the model "softens" or "hardens" briefs based on demographics
   alone, flag the prompt for revision.

This is out of scope for the current submission (the prompt explicitly
forbids policy recommendations, which removes the most common failure
mode), but documented here as the right next step.

### Cached fallback

If no `ANTHROPIC_API_KEY` is set, `generate_brief()` falls back to
hand-curated briefs in `data/processed/sample_briefs.json` for the top
six high-risk neighborhoods, and to a deterministic template for the
rest. The template still pulls every number from the features dict, so
the validator passes either way. This guarantees the rest of the
pipeline runs without API access.

---

## 4. Statistical methods

The project deliberately uses simple methods because the deliverable is
a tool for non-experts, not a research paper.

- **Min-max normalization** — chosen over z-score so each component
  lives in `[0, 1]` and the composite has a natural 0-100 interpretation.
- **3-year mean** for code violations — smooths year-to-year reporting
  noise without hiding longer-term trends.
- **Most-recent-year** for demographic context — uses the freshest
  available estimate rather than averaging a slow-moving variable.
- **Linear OLS trend** in EDA scatter plots — for visual orientation
  only; no inference is drawn from the slope.

No model fitting. No regression coefficients are reported as causal.
The composite is a *ranking aid*, not a prediction.

---

## 5. Limitations and caveats

1. **Inspection bias.** Lead inspections are complaint- or
   program-driven, not random. Hazard rates are conditional on
   inspection, not population prevalence. A neighborhood with low
   inspection volume could be safer or could simply be under-sampled.
2. **Code-enforcement bias.** Violation counts reflect reporting and
   enforcement capacity in addition to actual condition. Two
   neighborhoods with identical housing condition could have very
   different violation counts.
3. **Income–housing-age correlation.** The strongest predictor
   (pre-1978 share) correlates strongly with neighborhood income. Any
   policy keyed on the score will track economic disadvantage closely.
   This is a feature for some uses (targeting the most-affected
   neighborhoods) and a bug for others (a tool that just re-encodes
   income would not be useful). The dashboard surfaces income alongside
   the composite so this is visible.
4. **Map geometry.** Marker positions use approximate centroids, not
   the official city neighborhood boundaries. Production use should
   swap in the city GeoJSON.
5. **Sample data is synthetic.** The values shipped in this repo are
   illustrative. The relative ordering of neighborhoods is plausible
   given known Syracuse housing patterns, but no individual number
   should be cited as a Syracuse statistic.
6. **No causal claims.** The composite is a *ranking aid*. Using it to
   compare neighborhoods is appropriate; using it to estimate
   childhood blood-lead-level outcomes is not.

---

## 6. Reproducibility

- **Deterministic sample data.** `src/generate_sample_data.py` uses
  `seed=42`. Re-running produces byte-identical CSVs.
- **Pinned dependency floors** in `requirements.txt` (no upper bounds,
  but documented floors).
- **Tests assert exact row counts** so structural drift in the sample
  data fails CI immediately.
- **Cached LLM briefs** are checked into the repo so that the
  validation pipeline is reproducible without network access.
