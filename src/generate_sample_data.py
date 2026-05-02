"""
Generate illustrative sample datasets that mimic the schema of real
Syracuse Open Data portal datasets used by this project.

Run from the repo root:
    python -m src.generate_sample_data

Outputs CSVs into data/raw/. All values are synthetic but plausible — the
neighborhood names are real, and the relative risk patterns (e.g. older
housing stock concentrated in Near Westside, Park Ave, Westcott) reflect
publicly known Syracuse housing characteristics. See README and
METHODOLOGY for the full disclaimer about real vs. illustrative data.
"""
from __future__ import annotations

import csv
from pathlib import Path
import random

RAW_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"

# Real Syracuse neighborhoods. Risk tier reflects publicly known patterns
# of pre-1978 housing concentration (the primary residential lead-paint
# risk factor) — but the underlying numbers below are synthetic.
NEIGHBORHOODS = [
    # (name, tier 1=highest risk … 3=lower risk, approx population)
    ("Near Westside",       1, 4200),
    ("Park Ave",            1, 5100),
    ("Hawley-Green",        1, 1900),
    ("Northside",           1, 9800),
    ("Southside",           1, 11200),
    ("Westcott",            1, 6400),
    ("Strathmore",          2, 5800),
    ("Tipperary Hill",      2, 4500),
    ("Eastwood",            2, 12000),
    ("Salt Springs",        2, 3700),
    ("Lincoln Hill",        2, 2100),
    ("Washington Square",   2, 1600),
    ("Near Eastside",       2, 3300),
    ("Court-Woodlawn",      2, 4900),
    ("Sedgwick",            3, 5200),
    ("Meadowbrook",         3, 4100),
    ("Outer Comstock",      3, 3600),
    ("North Valley",        3, 4800),
    ("University Hill",     3, 5500),
    ("Valley",              3, 6700),
]


def _tier_params(tier: int) -> dict:
    """Risk-tier-specific distribution parameters for synthetic generation."""
    return {
        1: dict(pre1978_lo=0.88, pre1978_hi=0.97, median_year_lo=1905, median_year_hi=1925,
                hazard_rate_lo=0.34, hazard_rate_hi=0.52, viol_per_1k_lo=42, viol_per_1k_hi=78,
                income_lo=24000, income_hi=38000, kids_lo=0.09, kids_hi=0.13),
        2: dict(pre1978_lo=0.62, pre1978_hi=0.85, median_year_lo=1925, median_year_hi=1955,
                hazard_rate_lo=0.18, hazard_rate_hi=0.32, viol_per_1k_lo=18, viol_per_1k_hi=40,
                income_lo=38000, income_hi=58000, kids_lo=0.06, kids_hi=0.10),
        3: dict(pre1978_lo=0.25, pre1978_hi=0.55, median_year_lo=1955, median_year_hi=1985,
                hazard_rate_lo=0.06, hazard_rate_hi=0.16, viol_per_1k_lo=4, viol_per_1k_hi=16,
                income_lo=52000, income_hi=82000, kids_lo=0.04, kids_hi=0.08),
    }[tier]


def generate(seed: int = 42) -> None:
    rng = random.Random(seed)
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    # neighborhoods.csv — base table
    with (RAW_DIR / "neighborhoods.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["neighborhood_id", "neighborhood", "estimated_population",
                    "approx_centroid_lat", "approx_centroid_lon"])
        # Approximate Syracuse-area centroids for reference; not survey-grade.
        base_lat, base_lon = 43.0481, -76.1474
        for i, (name, _tier, pop) in enumerate(NEIGHBORHOODS, start=1):
            jitter_lat = rng.uniform(-0.025, 0.025)
            jitter_lon = rng.uniform(-0.035, 0.035)
            w.writerow([i, name, pop,
                        round(base_lat + jitter_lat, 5),
                        round(base_lon + jitter_lon, 5)])

    # housing_age.csv — housing stock summary per neighborhood
    with (RAW_DIR / "housing_age.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["neighborhood_id", "neighborhood", "total_housing_units",
                    "pre_1978_units", "pre_1978_pct", "median_year_built"])
        for i, (name, tier, pop) in enumerate(NEIGHBORHOODS, start=1):
            p = _tier_params(tier)
            units = max(400, int(pop / rng.uniform(2.1, 2.6)))
            pre_pct = round(rng.uniform(p["pre1978_lo"], p["pre1978_hi"]), 3)
            pre_units = int(units * pre_pct)
            myb = rng.randint(p["median_year_lo"], p["median_year_hi"])
            w.writerow([i, name, units, pre_units, pre_pct, myb])

    # lead_inspections.csv — individual inspection records (long format)
    with (RAW_DIR / "lead_inspections.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["inspection_id", "neighborhood_id", "neighborhood",
                    "inspection_date", "property_year_built",
                    "hazard_found", "hazard_severity"])
        inspection_id = 1
        for i, (name, tier, pop) in enumerate(NEIGHBORHOODS, start=1):
            p = _tier_params(tier)
            n_inspections = rng.randint(40, 120) if tier == 1 else rng.randint(15, 60)
            for _ in range(n_inspections):
                year_lo, year_hi = (1895, 1979) if rng.random() < 0.78 else (1980, 2015)
                pyb = rng.randint(year_lo, year_hi)
                hazard = rng.random() < rng.uniform(p["hazard_rate_lo"], p["hazard_rate_hi"]) \
                         if pyb < 1978 else rng.random() < 0.04
                severity = ""
                if hazard:
                    severity = rng.choices(
                        ["minor", "moderate", "severe"],
                        weights=[0.45, 0.40, 0.15],
                    )[0]
                month = rng.randint(1, 12)
                day = rng.randint(1, 28)
                year = rng.randint(2019, 2024)
                w.writerow([inspection_id, i, name,
                            f"{year:04d}-{month:02d}-{day:02d}",
                            pyb, "Y" if hazard else "N", severity])
                inspection_id += 1

    # code_violations.csv — code violation rates per neighborhood (rolled up)
    with (RAW_DIR / "code_violations.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["neighborhood_id", "neighborhood", "year",
                    "total_violations", "violations_per_1000_residents",
                    "median_household_income_usd", "pct_children_under_6"])
        for i, (name, tier, pop) in enumerate(NEIGHBORHOODS, start=1):
            p = _tier_params(tier)
            for year in (2022, 2023, 2024):
                v_per_1k = round(rng.uniform(p["viol_per_1k_lo"], p["viol_per_1k_hi"]), 1)
                total = int(round(v_per_1k * pop / 1000))
                income = int(rng.uniform(p["income_lo"], p["income_hi"]))
                kids = round(rng.uniform(p["kids_lo"], p["kids_hi"]), 3)
                w.writerow([i, name, year, total, v_per_1k, income, kids])

    print(f"Wrote sample CSVs to {RAW_DIR}")
    for f in sorted(RAW_DIR.iterdir()):
        print(f"  - {f.name}")


if __name__ == "__main__":
    generate()
