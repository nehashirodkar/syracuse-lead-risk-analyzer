"""Tests for LLM-output validation utilities (Task 5 ground-truth pattern)."""
from __future__ import annotations

import pandas as pd

from src.validation import (
    extract_percentages,
    validate_briefs,
    validate_pre_1978_claim,
)


def _ground_truth() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "neighborhood": ["Westcott", "Eastwood"],
            "pre_1978_pct": [0.937, 0.55],
        }
    )


def test_extract_percentages_simple():
    text = "About 93.7% of homes are pre-1978, and 12% of residents are under 6."
    assert extract_percentages(text) == [93.7, 12.0]


def test_extract_percentages_returns_empty_when_none():
    assert extract_percentages("No numbers here at all.") == []


def test_validate_pre_1978_claim_passes_within_tolerance():
    brief = "In Westcott, 93.5% of housing predates the 1978 lead-paint ban."
    finding = validate_pre_1978_claim(brief, "Westcott", _ground_truth())
    assert finding is not None
    assert finding.passed is True


def test_validate_pre_1978_claim_fails_when_off():
    brief = "In Westcott, 50.0% of housing predates the 1978 lead-paint ban."
    finding = validate_pre_1978_claim(brief, "Westcott", _ground_truth())
    assert finding is not None
    assert finding.passed is False


def test_validate_pre_1978_claim_returns_none_when_no_percentage():
    brief = "Westcott has older housing stock than most other neighborhoods."
    finding = validate_pre_1978_claim(brief, "Westcott", _ground_truth())
    assert finding is None


def test_validate_briefs_aggregates_findings():
    briefs = {
        "Westcott": "In Westcott, 93.7% of housing predates 1978.",
        "Eastwood": "In Eastwood, 90.0% of housing predates 1978.",  # wrong
    }
    report = validate_briefs(briefs, _ground_truth())
    assert len(report.findings) == 2
    assert report.num_failed == 1
    assert report.all_passed is False
