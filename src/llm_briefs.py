"""
LLM-augmented neighborhood briefs.

`generate_brief(neighborhood, features)` produces a 3-4 sentence
plain-English summary suitable for residents and city officials. Two
modes:

* **Live** — when `ANTHROPIC_API_KEY` is set in the environment and the
  `anthropic` SDK is installed, calls Claude with a carefully-scoped
  prompt that injects ground-truth numeric features directly into the
  context. The prompt explicitly forbids speculation and instructs the
  model to use the supplied numbers verbatim.

* **Cached** — falls back to deterministic, hand-curated briefs in
  `data/processed/sample_briefs.json`. This means the rest of the
  pipeline (notebook, dashboard, validation) runs end-to-end without
  any API key.

In both modes the output flows through `validation.validate_briefs()`
before being shown to a user, applying the Task 5 ground-truth pattern.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

REPO_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_BRIEFS_PATH = REPO_ROOT / "data" / "processed" / "sample_briefs.json"

PROMPT_TEMPLATE = """\
You are writing a short neighborhood brief about residential lead
exposure risk for residents of Syracuse, NY.

Use ONLY the numeric features supplied below. Do NOT invent statistics,
do NOT speculate about causes beyond what the features support, and do
NOT make policy recommendations.

Neighborhood: {neighborhood}
Features:
- Pre-1978 housing share: {pre_1978_pct_pct}% (lead-paint era stock)
- Inspection hazard rate: {inspection_hazard_rate_pct}% of inspections found a hazard
- Code violations per 1,000 residents (3-year mean): {violations_per_1000_residents}
- Share of children under 6: {pct_children_under_6_pct}%
- Composite risk score: {composite_risk_score}/100 ({risk_tier} tier)

Write 3-4 sentences. Lead with the headline number (pre-1978 housing
share, expressed as a percent). Be factual, neutral, and concrete.
Do not use the word "speculate". Do not include a closing summary line.
"""


def _format_prompt(neighborhood: str, features: dict) -> str:
    return PROMPT_TEMPLATE.format(
        neighborhood=neighborhood,
        pre_1978_pct_pct=round(features["pre_1978_pct"] * 100, 1),
        inspection_hazard_rate_pct=round(features["inspection_hazard_rate"] * 100, 1),
        violations_per_1000_residents=round(features["violations_per_1000_residents"], 1),
        pct_children_under_6_pct=round(features["pct_children_under_6"] * 100, 1),
        composite_risk_score=features["composite_risk_score"],
        risk_tier=features["risk_tier"],
    )


def _load_cached_briefs() -> dict:
    if not SAMPLE_BRIEFS_PATH.exists():
        return {}
    return json.loads(SAMPLE_BRIEFS_PATH.read_text(encoding="utf-8"))


def _generate_live(prompt: str, model: str = "claude-opus-4-7") -> Optional[str]:
    """Call Claude. Returns None if SDK or key isn't available."""
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        return None
    try:
        import anthropic  # type: ignore
    except ImportError:
        return None

    client = anthropic.Anthropic(api_key=api_key)
    msg = client.messages.create(
        model=model,
        max_tokens=400,
        messages=[{"role": "user", "content": prompt}],
    )
    return msg.content[0].text.strip()


def _build_cached_brief(neighborhood: str, features: dict) -> str:
    """Deterministic fallback brief. Numbers are pulled from the features dict
    so the validation layer's ground-truth check still passes."""
    pre = round(features["pre_1978_pct"] * 100, 1)
    haz = round(features["inspection_hazard_rate"] * 100, 1)
    viol = round(features["violations_per_1000_residents"], 1)
    kids = round(features["pct_children_under_6"] * 100, 1)
    tier = features["risk_tier"]
    return (
        f"In {neighborhood}, {pre}% of housing predates the 1978 federal lead-paint "
        f"ban, placing the area in the {tier.lower()} composite risk tier. "
        f"Recent inspections identified lead hazards in {haz}% of properties evaluated, "
        f"and the neighborhood records {viol} housing code violations per 1,000 residents. "
        f"An estimated {kids}% of residents are under six years old — the age group most "
        f"vulnerable to lead's neurodevelopmental effects."
    )


def generate_brief(neighborhood: str, features: dict, prefer_live: bool = True) -> dict:
    """
    Returns `{'brief': str, 'source': 'live'|'cached_curated'|'cached_template'}`.

    Resolution order:
      1. If `prefer_live` and ANTHROPIC_API_KEY + sdk available → live call.
      2. If a curated brief exists in sample_briefs.json → use that.
      3. Otherwise → deterministic template using the features dict.
    """
    prompt = _format_prompt(neighborhood, features)

    if prefer_live:
        live = _generate_live(prompt)
        if live:
            return {"brief": live, "source": "live"}

    cached = _load_cached_briefs().get(neighborhood)
    if cached:
        return {"brief": cached, "source": "cached_curated"}

    return {"brief": _build_cached_brief(neighborhood, features), "source": "cached_template"}


def generate_all_briefs(risk_table_df, prefer_live: bool = False) -> dict[str, dict]:
    """Generate briefs for every neighborhood in the risk table."""
    out = {}
    for _, row in risk_table_df.iterrows():
        out[row["neighborhood"]] = generate_brief(
            row["neighborhood"], row.to_dict(), prefer_live=prefer_live
        )
    return out
