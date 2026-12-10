"""Bangladesh individual income tax estimate (resident taxpayer).

The AI model only classifies credits; every tax figure is computed here so the
maths is deterministic. Rates below are the slab rates the project assumes —
verify them against the current NBR Finance Act before relying on the output.
"""
from datetime import date
from math import ceil
from typing import Any

# (slab width in BDT or None for "remainder", rate) applied above the tax-free threshold.
# Finance Act 2026, assessment years 2026-27 and 2027-28.
SLABS: list[tuple[float | None, float]] = [
    (300_000, 0.10),
    (400_000, 0.15),
    (500_000, 0.20),
    (2_000_000, 0.25),
    (None, 0.30),
]

TAX_FREE_THRESHOLDS = {
    "GENERAL": 400_000.0,
    "FEMALE": 450_000.0,
    "SENIOR_65_PLUS": 450_000.0,
    "DISABLED": 525_000.0,
    "FREEDOM_FIGHTER": 550_000.0,
}

# Flat minimum tax when total income exceeds the threshold (no city-based tiers).
MINIMUM_TAX = 5_000.0

SALARY_EXEMPTION_CAP = 450_000.0
SALARY_EXEMPTION_FRACTION = 1 / 3
RENT_DEDUCTION_FRACTION = 0.25

# income_analysis key -> income_tax source
TAXABLE_KEYS = {
    "salary_income": "salary",
    "rental_income": "house_rent",
    "business_income": "business",
    "agricultural_income": "agricultural",
    "other_sources_income": "other",
}
# Credits deliberately left out of the slab calculation (reported separately).
EXCLUDED_KEYS = {
    "capital_gain": "Capital gains are taxed separately from slab income; not included here.",
    "financial_assets_income": (
        "Interest, dividends and similar financial-asset income are excluded "
        "from taxable income by project policy."
    ),
    "unknown_credit": "Origin unknown; cannot be treated as income without verification.",
}


# (income_analysis key, sub_category) pairs that are tax-free by project policy.
TAX_FREE_SUBCATEGORIES = {
    ("business_income", "freelancing income"): "Freelancing income is treated as tax-free by project policy.",
}


def _tax_free_amount(income: dict[str, Any], key: str, sub: str) -> float:
    section = income.get(key)
    if not isinstance(section, dict):
        return 0.0
    total = 0.0
    for t in section.get("transactions") or []:
        if isinstance(t, dict) and str(t.get("sub_category") or "").strip().lower() == sub:
            amount = t.get("amount")
            if isinstance(amount, (int, float)):
                total += float(amount)
    return min(total, _amount(section))


def _amount(section: Any) -> float:
    if isinstance(section, dict):
        value = section.get("total_amount")
        if isinstance(value, (int, float)):
            return float(value)
    return 0.0


def _parse_date(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def _income_year(end: date) -> tuple[str, str]:
    """Income year runs 1 Jul - 30 Jun; assessment year is the following year."""
    start_year = end.year if end.month >= 7 else end.year - 1
    income_year = f"{start_year}-{start_year + 1}"
    assessment_year = f"{start_year + 1}-{start_year + 2}"
    return income_year, assessment_year


def _net_taxable(sources: dict[str, float]) -> dict[str, dict[str, float]]:
    out = {}
    for name, gross in sources.items():
        exempt = 0.0
        if name == "salary":
            exempt = min(gross * SALARY_EXEMPTION_FRACTION, SALARY_EXEMPTION_CAP)
        elif name == "house_rent":
            exempt = gross * RENT_DEDUCTION_FRACTION
        out[name] = {
            "gross": round(gross, 2),
            "exempt": round(exempt, 2),
            "net_taxable": round(gross - exempt, 2),
        }
    return out


def _apply_slabs(taxable: float, threshold: float) -> tuple[list[dict], float]:
    breakdown = [{
        "slab": f"First {threshold:.0f}", "minimum_income": 0.0, "maximum_income": threshold,
        "tax_rate": 0, "applicable_income": round(min(taxable, threshold), 2), "tax_amount": 0.0,
    }]
    remaining = max(taxable - threshold, 0.0)
    total, floor = 0.0, threshold
    for width, rate in SLABS:
        part = remaining if width is None else min(remaining, width)
        tax = part * rate
        breakdown.append({
            "slab": "Remaining Income" if width is None else f"Next {width:.0f}",
            "minimum_income": floor,
            "maximum_income": None if width is None else floor + width,
            "tax_rate": round(rate * 100),
            "applicable_income": round(part, 2),
            "tax_amount": round(tax, 2),
        })
        total += tax
        remaining -= part
        if width is not None:
            floor += width
    return breakdown, round(total, 2)


def _tax_for(sources: dict[str, float], threshold: float):
    by_source = _net_taxable(sources)
    taxable = round(sum(s["net_taxable"] for s in by_source.values()), 2)
    breakdown, slab_tax = _apply_slabs(taxable, threshold)
    minimum_applied = None
    estimated = slab_tax
    if taxable > threshold and slab_tax < MINIMUM_TAX:
        estimated, minimum_applied = MINIMUM_TAX, MINIMUM_TAX
    return by_source, taxable, breakdown, slab_tax, minimum_applied, estimated


def calculate_income_tax(
    report: dict[str, Any],
    *,
    taxpayer_category: str = "GENERAL",
    tax_already_deducted: float = 0.0,
) -> dict[str, Any]:
    """Build the `income_tax` section from the AI's `income_analysis`."""
    income = report.get("income_analysis") or {}
    period = (report.get("report_metadata") or {}).get("analysis_period") or {}
    start, end = _parse_date(period.get("start_date")), _parse_date(period.get("end_date"))

    category = taxpayer_category if taxpayer_category in TAX_FREE_THRESHOLDS else "GENERAL"
    threshold = TAX_FREE_THRESHOLDS[category]

    sources = dict.fromkeys(set(TAXABLE_KEYS.values()), 0.0)
    for key, source in TAXABLE_KEYS.items():
        sources[source] += _amount(income.get(key))

    excluded = []
    for (key, sub), reason in TAX_FREE_SUBCATEGORIES.items():
        free = _tax_free_amount(income, key, sub)
        if free > 0:
            sources[TAXABLE_KEYS[key]] -= free
            excluded.append({"category": sub.upper().replace(" ", "_"), "amount": round(free, 2), "reason": reason})
    excluded += [
        {"category": key.upper(), "amount": round(_amount(income.get(key)), 2), "reason": reason}
        for key, reason in EXCLUDED_KEYS.items()
        if _amount(income.get(key)) > 0
    ]

    missing: list[str] = []
    months = None
    income_year = assessment_year = None
    if start and end and end >= start:
        months = max(1, ceil(((end - start).days + 1) / 30.4375 - 0.1))
        income_year, assessment_year = _income_year(end)
    else:
        missing.append("Valid statement start/end dates (needed for income year and annualization).")
    if sum(sources.values()) <= 0:
        missing.append("No taxable income identified in the statements.")

    by_source, taxable, breakdown, slab_tax, minimum_applied, estimated = _tax_for(sources, threshold)

    annualized = {"applicable": False, "annual_taxable_income": None, "annual_estimated_tax": None}
    if months and months < 12:
        factor = 12 / months
        _, a_taxable, _, _, _, a_tax = _tax_for(
            {k: v * factor for k, v in sources.items()}, threshold
        )
        annualized = {
            "applicable": True,
            "annual_taxable_income": a_taxable,
            "annual_estimated_tax": a_tax,
        }

    no_income = sum(sources.values()) <= 0
    if no_income:
        status, estimated = "INSUFFICIENT_INFORMATION", None
    else:
        status = "ESTIMATED"

    net_payable = None if estimated is None else round(max(estimated - tax_already_deducted, 0.0), 2)

    return {
        "income_year": income_year,
        "assessment_year": assessment_year,
        "months_covered": months,
        "taxpayer_category_assumed": category,
        "tax_free_threshold_used": threshold,
        "taxable_income_sources": by_source,
        "total_taxable_income": taxable,
        "excluded_credits": excluded,
        "slab_breakdown": breakdown,
        "tax_before_minimum": slab_tax,
        "minimum_tax_applied": minimum_applied,
        "estimated_income_tax": estimated,
        "tax_already_deducted": tax_already_deducted,
        "net_tax_payable": net_payable,
        "annualized_estimate": annualized,
        "status": status,
        "is_estimate_only": True,
        "notes": [
            "Estimate only; not the actual tax liability.",
            "Bank interest, dividends, loans, transfers, refunds and unknown credits are excluded.",
            "No investment rebate or net-wealth surcharge applied.",
        ],
        "missing_information": missing,
    }
