# TECHNICAL.md — Architecture and Developer Guide

This document is for developers maintaining or extending the Syracuse
Neighborhood Lead Risk Analyzer. Companion docs:

- [`README.md`](README.md) — project overview, audience, quick start.
- [`METHODOLOGY.md`](METHODOLOGY.md) — analytical approach, weight rationale, LLM validation strategy.
- [`data/data_dictionary.md`](data/data_dictionary.md) — schema reference for every column.

---

## Architecture overview

```
                      +-------------------------------+
                      |  data/raw/*.csv               |
                      |  (or live Socrata fetch)      |
                      +---------------+---------------+
                                      |
                                      v
                      +---------------+---------------+
                      |  src/data_loader.py           |
                      |  load_local() / fetch_socrata |
                      +---------------+---------------+
                                      |  Datasets
                                      v
+----------------+    +---------------+---------------+    +----------------+
|  src/analysis  |--->|  composite_risk_score table   |<---|   tests/       |
|  scoring + agg |    +---------------+---------------+    |  pytest        |
+----------------+                    |                    +----------------+
                                      v
                      +---------------+---------------+
                      |  src/llm_briefs.py            |
                      |  prompt + Claude / cache      |
                      +---------------+---------------+
                                      |
                                      v
                      +---------------+---------------+
                      |  src/validation.py            |
                      |  ground-truth percent check   |
                      +---------------+---------------+
                                      |
                                      v
                      +---------------+---------------+
                      |  app/streamlit_app.py         |
                      |  Overview / Map / Brief views |
                      +-------------------------------+
```

**Key design decisions:**

- **One module per responsibility.** `data_loader` knows how to fetch data, `analysis` knows the math, `llm_briefs` knows how to talk to Claude, `validation` knows how to check claims. The Streamlit app composes them; nothing flows the other direction.
- **Local sample data is the default.** The repo runs end-to-end with no API keys and no internet access. Live data is opt-in via `fetch_socrata_dataset()` and a column-mapping step.
- **LLM use is gated behind validation.** Every brief flows through `validate_pre_1978_claim()` before it reaches a user.
- **Reproducible sample data.** `src/generate_sample_data.py` is deterministic (`seed=42`) so the test suite asserts exact row counts.

---

## Code organization

| Path | Role |
|---|---|
| `src/__init__.py` | Package marker, version. |
| `src/data_loader.py` | `Datasets` bundle, `load_local()`, `fetch_socrata_dataset()`. |
| `src/analysis.py` | `compute_composite_risk()`, `compute_inspection_hazard_rate()`, `_min_max()`. |
| `src/llm_briefs.py` | `generate_brief()`, prompt template, live + cached fallback. |
| `src/validation.py` | `ValidationFinding`, `ValidationReport`, `validate_pre_1978_claim()`. |
| `src/generate_sample_data.py` | Deterministic sample-data generator. |
| `app/streamlit_app.py` | Three-view interactive dashboard. |
| `tests/test_analysis.py` | 9 tests on scoring math. |
| `tests/test_validation.py` | 6 tests on the validator. |
| `notebooks/01_exploration.ipynb` | Phase 2 EDA report. |

---

## Development setup

**Requirements:** Python 3.10+ (3.13 tested), pip.

```bash
git clone https://github.com/nehashirodkar/syracuse-lead-risk-analyzer.git
cd syracuse-lead-risk-analyzer
python -m venv .venv
source .venv/bin/activate     # on Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

**Optional** — copy `.env.example` to `.env` and fill in:

- `ANTHROPIC_API_KEY` — for live LLM brief generation.
- `SOCRATA_APP_TOKEN` — for live data.syr.gov fetches with higher rate limits.

Without these, the project still runs end-to-end using cached briefs and shipped sample data.

---

## Running locally

| Task | Command |
|---|---|
| Regenerate sample data | `python -m src.generate_sample_data` |
| Run tests | `pytest tests/ -v` |
| Run dashboard | `streamlit run app/streamlit_app.py` |
| Run notebook | `jupyter notebook notebooks/01_exploration.ipynb` |
| Generate processed CSV | `python -c "from src.data_loader import load_local; from src.analysis import compute_composite_risk; compute_composite_risk(load_local()).df.to_csv('data/processed/neighborhood_risk_scores.csv', index=False)"` |

### Pytest plugin conflicts

If your environment has third-party pytest plugins that fail to import
(e.g. a broken `langsmith` install missing `xxhash`), you can disable
plugin auto-discovery for one run:

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 pytest tests/ -v
```

This is unrelated to the project's own code and is documented here
because it tripped us up during development on a Conda-based machine.

---

## Public API summary

```python
from src.data_loader import load_local, fetch_socrata_dataset
from src.analysis import compute_composite_risk, DEFAULT_WEIGHTS
from src.llm_briefs import generate_brief, generate_all_briefs
from src.validation import validate_briefs, validate_pre_1978_claim

ds = load_local()
risk_table = compute_composite_risk(ds)            # RiskTable wrapper
top5 = risk_table.top_n(5)                          # DataFrame
brief = generate_brief("Westcott", row_dict)        # {'brief': str, 'source': str}
report = validate_briefs(briefs_dict, risk_table.df)  # ValidationReport
```

### Customizing the composite weights

```python
custom_weights = {
    "pre_1978_pct": 0.50,
    "inspection_hazard_rate": 0.30,
    "violations_per_1000_residents": 0.10,
    "pct_children_under_6": 0.10,
}
rt = compute_composite_risk(ds, weights=custom_weights)
```

Weights must sum to exactly 1.0; the function raises `ValueError`
otherwise.

---

## Testing

15 tests across two files; full suite runs in <2 seconds.

| File | Coverage |
|---|---|
| `tests/test_analysis.py` | Loader shapes, hazard-rate manual cross-check, composite well-formedness, tier thresholds, weight-sum validation, min-max edge cases, top-N ordering. |
| `tests/test_validation.py` | Percent extraction, pass/fail/no-claim paths, multi-brief aggregation. |

Add new tests under `tests/` matching the `test_*.py` convention. The
`Datasets` fixture in `test_analysis.py` is module-scoped to keep
runtime down.

---

## Deployment notes

The Streamlit app is a single-file deployment target.

- **Streamlit Community Cloud:** point at `app/streamlit_app.py`, set `requirements.txt` as the dependency file, add `ANTHROPIC_API_KEY` as a secret if you want live briefs.
- **Self-hosted:** `streamlit run app/streamlit_app.py --server.port 8501`. Behind nginx, set `--server.address 0.0.0.0` and configure WebSocket support.
- **Caching:** `_load()` in the app uses `@st.cache_data` so the data pipeline runs once per session. Bust the cache by changing the underlying CSVs or restarting the app.

For a production deployment that consumes live data.syr.gov data, replace the `_load()` body with `fetch_socrata_dataset(<dataset_id>, app_token=os.environ["SOCRATA_APP_TOKEN"])` and a column-mapping shim — see `METHODOLOGY.md` §"From sample to live data".

---

## Future work

- Wire up live data.syr.gov dataset IDs (currently the swap is documented but not wired).
- Replace approximate centroids with the official City of Syracuse neighborhood GeoJSON.
- Implement the Task 8-style `framing_audit()` stub in `validation.py`.
- Add a longitudinal view of inspection hazard rate over the 2019-2024 window.
- Add per-property drill-down (out of scope tonight; would require redaction review).
