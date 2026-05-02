# Syracuse Neighborhood Lead Risk Analyzer — One-Page Summary

**A civic-data tool that ranks Syracuse, NY neighborhoods by composite
residential lead-exposure risk and explains each ranking in plain
English.**

---

## Why it matters

Syracuse has one of the highest documented rates of childhood lead
poisoning among comparable U.S. cities. The City of Syracuse publishes
the building blocks for understanding this problem on
[data.syr.gov](https://data.syr.gov/) — housing age, code enforcement,
lead inspection results, demographics — but they live in separate
datasets with no unified view. Parents, landlords, and program staff
cannot get a quick read without substantial data work.

This tool gives them that read.

## What it does

- **Ranks all 20 city neighborhoods** by a composite 0-100 risk score
  combining four signals: pre-1978 housing share, lead inspection
  hazard rate, code violations per 1,000 residents, and the share of
  children under six.
- **Shows the data.** Every component value is visible alongside the
  composite, so users can see exactly what is driving each ranking.
- **Explains in plain English.** A short AI-generated brief
  accompanies each neighborhood, using only the underlying numbers
  and validated against them before display.
- **Maps it.** A geographic view shows where risk is concentrated.

## Who it serves

- Parents weighing a housing decision
- Landlords planning renovations on lead-paint-era stock
- City officials and program staff allocating abatement funding
- Community organizations and journalists tracking where code
  enforcement and lead hazards overlap

## How it was built

A focused Python package (data loaders, scoring, LLM briefs, output
validation) with full test coverage on the math, an interactive
Streamlit dashboard, and a Jupyter notebook documenting the
exploratory analysis.

The AI-generated briefs are a deliberate choice: the prompt is
constrained to use only supplied numeric features, and a separate
validation layer re-derives every percentage claim from the underlying
data before any brief reaches a user. If a brief drifts from the
numbers, the dashboard shows an error rather than a misleading
sentence.

## What it doesn't do

This is a *ranking aid*, not a predictive model. It does not estimate
childhood blood-lead-level outcomes, and it does not make policy
recommendations. The composite score's weights are illustrative and
should be reviewed with public-health experts before any policy use.

## Status

Submitted as the deliverable for Research Task 9 (Syracuse Open Data
Civic Project). The repository ships with illustrative sample data
that mirrors the schemas of the corresponding data.syr.gov datasets;
the live data wiring is documented and is a one-function-call swap
away.

## Where to find it

GitHub:  github.com/nehashirodkar/syracuse-lead-risk-analyzer
Contact: Neha Shirodkar — nehashirodkar98@gmail.com
