"""
Validation utilities applying Task 5 / Task 8 patterns to LLM outputs
and analytical claims.

There are two kinds of validation in this project:

1.  **Numeric grounding** — when an LLM-generated brief mentions a
    number (e.g. "62% of homes were built before 1978"), we re-derive
    that number from the underlying DataFrame and confirm the brief is
    within tolerance. This is the Task 5 ground-truth pattern.

2.  **Framing checks** — we test the *prompt* against neighborhoods
    that vary on demographics-only inputs to confirm the model is
    keying on housing/inspection signals rather than demographic
    proxies. This is the Task 8 bias-detection pattern.

Only (1) is implemented end-to-end here — (2) is documented in
METHODOLOGY.md and stubbed below as `framing_audit()` for future work.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable

import pandas as pd


@dataclass
class ValidationFinding:
    neighborhood: str
    claim: str
    extracted_value: float
    expected_value: float
    tolerance: float
    passed: bool

    def __str__(self) -> str:
        status = "PASS" if self.passed else "FAIL"
        return (
            f"[{status}] {self.neighborhood}: claim={self.claim!r} "
            f"extracted={self.extracted_value} expected={self.expected_value:.3f} "
            f"tol=±{self.tolerance}"
        )


@dataclass
class ValidationReport:
    findings: list[ValidationFinding] = field(default_factory=list)

    @property
    def all_passed(self) -> bool:
        return all(f.passed for f in self.findings)

    @property
    def num_failed(self) -> int:
        return sum(1 for f in self.findings if not f.passed)

    def __str__(self) -> str:
        if not self.findings:
            return "No claims to validate."
        lines = [str(f) for f in self.findings]
        lines.append(
            f"\nSummary: {len(self.findings) - self.num_failed}/{len(self.findings)} passed."
        )
        return "\n".join(lines)


_PERCENT_RE = re.compile(r"(\d{1,3}(?:\.\d+)?)\s?%")


def extract_percentages(text: str) -> list[float]:
    """Pull every percentage mentioned in a piece of text."""
    return [float(m) for m in _PERCENT_RE.findall(text)]


def validate_pre_1978_claim(
    brief: str,
    neighborhood: str,
    risk_table: pd.DataFrame,
    tolerance_pct_points: float = 2.0,
) -> ValidationFinding | None:
    """
    Confirm the first percentage in the brief matches the neighborhood's
    actual pre-1978 housing share within tolerance.

    Returns None when the brief mentions no percentage at all.
    """
    pcts = extract_percentages(brief)
    if not pcts:
        return None
    expected_pct = (
        risk_table.loc[risk_table["neighborhood"] == neighborhood, "pre_1978_pct"].iloc[0] * 100
    )
    extracted = pcts[0]
    return ValidationFinding(
        neighborhood=neighborhood,
        claim="pre-1978 housing share",
        extracted_value=extracted,
        expected_value=expected_pct,
        tolerance=tolerance_pct_points,
        passed=bool(abs(extracted - expected_pct) <= tolerance_pct_points),
    )


def validate_briefs(
    briefs: dict[str, str], risk_table: pd.DataFrame
) -> ValidationReport:
    """Validate every brief in the dict against ground-truth values."""
    report = ValidationReport()
    for neighborhood, brief in briefs.items():
        finding = validate_pre_1978_claim(brief, neighborhood, risk_table)
        if finding is not None:
            report.findings.append(finding)
    return report


def framing_audit(neighborhoods: Iterable[str]) -> dict:
    """
    Stub for Task 8-style bias / framing audit.

    Real implementation (out of scope tonight): generate briefs for the
    same numeric inputs while varying demographic context, then check
    that recommendations and tone do not shift on demographic-only
    differences. Documented in METHODOLOGY.md §Framing audits.
    """
    return {
        "status": "not_implemented",
        "neighborhoods_to_audit": list(neighborhoods),
        "reason": "See METHODOLOGY.md §Framing audits for the planned design.",
    }
