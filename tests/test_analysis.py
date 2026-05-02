"""Unit tests for the analysis module — the math the dashboard depends on."""
from __future__ import annotations

import pandas as pd
import pytest

from src.analysis import (
    DEFAULT_WEIGHTS,
    HIGH_TIER_THRESHOLD,
    MEDIUM_TIER_THRESHOLD,
    compute_composite_risk,
    compute_inspection_hazard_rate,
    _min_max,
)
from src.data_loader import Datasets, load_local


@pytest.fixture(scope="module")
def datasets() -> Datasets:
    return load_local()


def test_load_local_returns_all_four_tables(datasets: Datasets):
    assert len(datasets.neighborhoods) == 20
    assert len(datasets.housing_age) == 20
    assert len(datasets.code_violations) == 60  # 20 neighborhoods x 3 years
    assert len(datasets.lead_inspections) > 500


def test_inspection_hazard_rate_in_unit_interval(datasets: Datasets):
    rates = compute_inspection_hazard_rate(datasets.lead_inspections)
    assert (rates["inspection_hazard_rate"] >= 0).all()
    assert (rates["inspection_hazard_rate"] <= 1).all()
    # Each neighborhood should appear exactly once.
    assert rates["neighborhood"].is_unique


def test_inspection_hazard_rate_matches_manual_count(datasets: Datasets):
    """Spot-check one neighborhood's hazard rate against a manual calculation."""
    df = datasets.lead_inspections
    target = "Westcott"
    subset = df[df["neighborhood"] == target]
    expected = (subset["hazard_found"] == "Y").mean()

    rates = compute_inspection_hazard_rate(df)
    actual = rates.loc[rates["neighborhood"] == target, "inspection_hazard_rate"].iloc[0]
    assert actual == pytest.approx(expected, abs=1e-9)


def test_composite_risk_table_is_well_formed(datasets: Datasets):
    rt = compute_composite_risk(datasets)
    df = rt.df

    assert len(df) == 20
    assert set(df["risk_tier"].unique()) <= {"High", "Medium", "Low"}
    # Score must be in [0, 100].
    assert df["composite_risk_score"].between(0, 100).all()
    # Sorted descending by score.
    assert df["composite_risk_score"].is_monotonic_decreasing


def test_risk_tier_thresholds(datasets: Datasets):
    df = compute_composite_risk(datasets).df
    high = df[df["risk_tier"] == "High"]
    medium = df[df["risk_tier"] == "Medium"]
    low = df[df["risk_tier"] == "Low"]

    assert (high["composite_risk_score"] > HIGH_TIER_THRESHOLD).all()
    assert (medium["composite_risk_score"].between(MEDIUM_TIER_THRESHOLD, HIGH_TIER_THRESHOLD, inclusive="right")).all()
    assert (low["composite_risk_score"] <= MEDIUM_TIER_THRESHOLD).all()


def test_weights_must_sum_to_one(datasets: Datasets):
    bad_weights = {k: v + 0.1 for k, v in DEFAULT_WEIGHTS.items()}
    with pytest.raises(ValueError, match="Weights must sum"):
        compute_composite_risk(datasets, weights=bad_weights)


def test_min_max_handles_constant_series():
    constant = pd.Series([5.0, 5.0, 5.0, 5.0])
    scaled = _min_max(constant)
    assert (scaled == 0.5).all()


def test_min_max_scales_to_unit_interval():
    series = pd.Series([10.0, 20.0, 30.0, 40.0])
    scaled = _min_max(series)
    assert scaled.min() == pytest.approx(0.0)
    assert scaled.max() == pytest.approx(1.0)


def test_top_n_returns_highest_scores(datasets: Datasets):
    rt = compute_composite_risk(datasets)
    top5 = rt.top_n(5)
    assert len(top5) == 5
    assert top5["composite_risk_score"].is_monotonic_decreasing
    # Top5 should all be at-or-above the rest.
    rest_max = rt.df.iloc[5:]["composite_risk_score"].max()
    assert top5["composite_risk_score"].min() >= rest_max
