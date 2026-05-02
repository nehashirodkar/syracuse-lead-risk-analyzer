"""
Core analysis: aggregations, risk scoring, and feature engineering.

The composite risk score combines four normalized inputs that public
health literature consistently flags as drivers of childhood lead
exposure risk:

1. **Pre-1978 housing share** — the dominant residential lead-paint risk
   factor (lead paint was banned in 1978).
2. **Observed inspection hazard rate** — empirical evidence of lead
   hazards actually being found in the neighborhood.
3. **Code violations per 1,000 residents** — proxy for housing
   maintenance quality; deferred maintenance correlates with lead-paint
   deterioration.
4. **Share of children under 6** — the population most vulnerable to
   lead's neurodevelopmental effects.

Each component is min-max scaled to [0, 1] across neighborhoods and
combined with weights chosen to reflect the relative strength of the
underlying evidence (see METHODOLOGY.md for the full justification).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

import numpy as np
import pandas as pd

from .data_loader import Datasets

DEFAULT_WEIGHTS: Mapping[str, float] = {
    "pre_1978_pct": 0.40,
    "inspection_hazard_rate": 0.30,
    "violations_per_1000_residents": 0.20,
    "pct_children_under_6": 0.10,
}

HIGH_TIER_THRESHOLD = 66.0
MEDIUM_TIER_THRESHOLD = 33.0


@dataclass
class RiskTable:
    """Per-neighborhood risk features and composite score."""

    df: pd.DataFrame  # one row per neighborhood

    def top_n(self, n: int = 5) -> pd.DataFrame:
        return self.df.sort_values("composite_risk_score", ascending=False).head(n)


def compute_inspection_hazard_rate(lead_inspections: pd.DataFrame) -> pd.DataFrame:
    """Share of inspections per neighborhood where a hazard was found."""
    grp = (
        lead_inspections.assign(_hit=lambda d: (d["hazard_found"] == "Y").astype(int))
        .groupby("neighborhood", as_index=False)
        .agg(
            num_inspections=("inspection_id", "count"),
            num_hazards=("_hit", "sum"),
        )
    )
    grp["inspection_hazard_rate"] = grp["num_hazards"] / grp["num_inspections"]
    return grp


def _summarize_violations(code_violations: pd.DataFrame) -> pd.DataFrame:
    """3-year mean violation rate; most-recent-year demographics."""
    mean_rates = (
        code_violations.groupby("neighborhood", as_index=False)["violations_per_1000_residents"]
        .mean()
    )
    most_recent = code_violations.sort_values("year").groupby("neighborhood", as_index=False).tail(1)
    return mean_rates.merge(
        most_recent[
            ["neighborhood", "median_household_income_usd", "pct_children_under_6"]
        ],
        on="neighborhood",
    )


def _min_max(series: pd.Series) -> pd.Series:
    """Min-max scale to [0, 1]; constant series → 0.5 (no signal)."""
    lo, hi = series.min(), series.max()
    if hi == lo:
        return pd.Series([0.5] * len(series), index=series.index)
    return (series - lo) / (hi - lo)


def compute_composite_risk(
    datasets: Datasets, weights: Mapping[str, float] = DEFAULT_WEIGHTS
) -> RiskTable:
    """Build the per-neighborhood feature table and composite risk score."""
    if not np.isclose(sum(weights.values()), 1.0):
        raise ValueError(f"Weights must sum to 1.0, got {sum(weights.values()):.4f}")

    housing = datasets.housing_age[["neighborhood", "pre_1978_pct"]]
    hazards = compute_inspection_hazard_rate(datasets.lead_inspections)[
        ["neighborhood", "inspection_hazard_rate"]
    ]
    viol = _summarize_violations(datasets.code_violations)

    df = housing.merge(hazards, on="neighborhood", how="left").merge(viol, on="neighborhood", how="left")
    df["inspection_hazard_rate"] = df["inspection_hazard_rate"].fillna(0.0)

    scaled = pd.DataFrame({col: _min_max(df[col]) for col in weights})
    df["composite_risk_score"] = sum(scaled[col] * w for col, w in weights.items()) * 100.0
    df["composite_risk_score"] = df["composite_risk_score"].round(1)
    df["risk_tier"] = pd.cut(
        df["composite_risk_score"],
        bins=[-0.01, MEDIUM_TIER_THRESHOLD, HIGH_TIER_THRESHOLD, 100.01],
        labels=["Low", "Medium", "High"],
    ).astype(str)

    column_order = [
        "neighborhood",
        "pre_1978_pct",
        "inspection_hazard_rate",
        "violations_per_1000_residents",
        "pct_children_under_6",
        "median_household_income_usd",
        "composite_risk_score",
        "risk_tier",
    ]
    return RiskTable(df=df[column_order].sort_values("composite_risk_score", ascending=False).reset_index(drop=True))
