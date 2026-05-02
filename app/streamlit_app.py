"""
Streamlit dashboard for the Syracuse Neighborhood Lead Risk Analyzer.

Run from the repo root:

    streamlit run app/streamlit_app.py

Three views, controlled by a sidebar selector:
  - Overview: ranking table, distribution charts
  - Map: scatter map of neighborhoods sized by risk score
  - Neighborhood Brief: drill-down with LLM-generated narrative + validation
"""
from __future__ import annotations

import sys
from pathlib import Path

# Allow running without `pip install -e .` by putting the repo root on path.
REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import pandas as pd  # noqa: E402
import plotly.express as px  # noqa: E402
import streamlit as st  # noqa: E402

from src.analysis import compute_composite_risk  # noqa: E402
from src.data_loader import load_local  # noqa: E402
from src.llm_briefs import generate_brief  # noqa: E402
from src.validation import validate_pre_1978_claim  # noqa: E402


st.set_page_config(
    page_title="Syracuse Neighborhood Lead Risk Analyzer",
    page_icon=":house:",
    layout="wide",
)


@st.cache_data
def _load() -> tuple[pd.DataFrame, pd.DataFrame]:
    ds = load_local()
    risk = compute_composite_risk(ds).df
    return ds.neighborhoods, risk


neighborhoods, risk = _load()
risk_with_geo = risk.merge(
    neighborhoods[["neighborhood", "approx_centroid_lat", "approx_centroid_lon", "estimated_population"]],
    on="neighborhood",
    how="left",
)

# ---- Sidebar ----------------------------------------------------------------
st.sidebar.title("Syracuse Lead Risk")
view = st.sidebar.radio("View", ["Overview", "Map", "Neighborhood Brief"])
st.sidebar.markdown("---")
st.sidebar.markdown(
    "**Data**: illustrative sample data shipped with the repo. "
    "See `README.md` for how to wire up live data.syr.gov datasets."
)

# ---- Header -----------------------------------------------------------------
st.title("Syracuse Neighborhood Lead Risk Analyzer")
st.caption(
    "Ranks Syracuse neighborhoods by composite residential lead exposure risk "
    "using housing age, inspection hazard rates, code violations, and the share "
    "of residents under six. LLM-generated briefs are validated against the "
    "underlying data."
)

# ---- Views ------------------------------------------------------------------
if view == "Overview":
    col1, col2, col3 = st.columns(3)
    col1.metric("Neighborhoods analyzed", len(risk))
    col1.metric("High-risk tier", int((risk["risk_tier"] == "High").sum()))
    col2.metric("Highest risk score", f"{risk['composite_risk_score'].max():.1f}")
    col2.metric("Lowest risk score", f"{risk['composite_risk_score'].min():.1f}")
    col3.metric(
        "Avg pre-1978 housing share (high-risk)",
        f"{risk.loc[risk['risk_tier'] == 'High', 'pre_1978_pct'].mean() * 100:.1f}%",
    )

    st.subheader("Composite risk ranking")
    st.dataframe(
        risk.style.format(
            {
                "pre_1978_pct": "{:.1%}",
                "inspection_hazard_rate": "{:.1%}",
                "violations_per_1000_residents": "{:.1f}",
                "pct_children_under_6": "{:.1%}",
                "median_household_income_usd": "${:,.0f}",
                "composite_risk_score": "{:.1f}",
            }
        ),
        use_container_width=True,
    )

    st.subheader("Composite score by neighborhood")
    fig = px.bar(
        risk.sort_values("composite_risk_score"),
        x="composite_risk_score",
        y="neighborhood",
        color="risk_tier",
        color_discrete_map={"High": "#c0392b", "Medium": "#f39c12", "Low": "#27ae60"},
        orientation="h",
        height=600,
    )
    fig.update_layout(yaxis_title="", xaxis_title="Composite risk score (0-100)")
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("Pre-1978 housing share vs. inspection hazard rate")
    fig2 = px.scatter(
        risk,
        x="pre_1978_pct",
        y="inspection_hazard_rate",
        size="composite_risk_score",
        color="risk_tier",
        hover_name="neighborhood",
        color_discrete_map={"High": "#c0392b", "Medium": "#f39c12", "Low": "#27ae60"},
    )
    fig2.update_layout(
        xaxis_title="Share of housing built before 1978",
        yaxis_title="Inspection hazard rate",
    )
    st.plotly_chart(fig2, use_container_width=True)

elif view == "Map":
    st.subheader("Geographic distribution of risk")
    st.caption(
        "Marker centroids are approximate (not survey-grade); marker size scales "
        "with composite risk score."
    )
    fig = px.scatter_mapbox(
        risk_with_geo,
        lat="approx_centroid_lat",
        lon="approx_centroid_lon",
        size="composite_risk_score",
        color="risk_tier",
        color_discrete_map={"High": "#c0392b", "Medium": "#f39c12", "Low": "#27ae60"},
        hover_name="neighborhood",
        hover_data={
            "composite_risk_score": ":.1f",
            "pre_1978_pct": ":.1%",
            "inspection_hazard_rate": ":.1%",
            "approx_centroid_lat": False,
            "approx_centroid_lon": False,
        },
        zoom=11,
        height=600,
    )
    fig.update_layout(mapbox_style="open-street-map", margin={"l": 0, "r": 0, "t": 0, "b": 0})
    st.plotly_chart(fig, use_container_width=True)

elif view == "Neighborhood Brief":
    st.subheader("Plain-English neighborhood brief")
    options = risk["neighborhood"].tolist()
    selected = st.selectbox("Select a neighborhood", options)
    row = risk[risk["neighborhood"] == selected].iloc[0]

    cols = st.columns(4)
    cols[0].metric("Composite risk", f"{row['composite_risk_score']:.1f}", row["risk_tier"])
    cols[1].metric("Pre-1978 housing", f"{row['pre_1978_pct'] * 100:.1f}%")
    cols[2].metric("Hazard rate", f"{row['inspection_hazard_rate'] * 100:.1f}%")
    cols[3].metric("Children under 6", f"{row['pct_children_under_6'] * 100:.1f}%")

    result = generate_brief(selected, row.to_dict(), prefer_live=False)
    st.markdown(f"#### Brief — _source: `{result['source']}`_")
    st.write(result["brief"])

    finding = validate_pre_1978_claim(result["brief"], selected, risk)
    if finding is None:
        st.info("No numeric claim detected in the brief — nothing to validate.")
    elif finding.passed:
        st.success(
            f"Validation passed: brief states {finding.extracted_value}% pre-1978 housing, "
            f"ground truth is {finding.expected_value:.1f}% (tolerance ±{finding.tolerance})."
        )
    else:
        st.error(
            f"Validation failed: brief states {finding.extracted_value}% but "
            f"ground truth is {finding.expected_value:.1f}% (tolerance ±{finding.tolerance})."
        )
