
from datetime import date
from math import ceil
from typing import Any

# ---------- Tax rules (Finance Act 2026) ----------

# Tax-free income for each type of taxpayer (BDT)
TAX_FREE_LIMIT = {
    "GENERAL": 400_000,
    "FEMALE": 450_000,
    "SENIOR_65_PLUS": 450_000,
    "DISABLED": 525_000,
    "FREEDOM_FIGHTER": 550_000,
}

# After the tax-free limit, income is taxed in steps.
# Each step is (size of the step, tax rate). `None` means "all the rest".
TAX_STEPS = [
    (300_000, 0.10),
    (400_000, 0.15),
    (500_000, 0.20),
    (2_000_000, 0.25),
    (None, 0.30),
]

MINIMUM_TAX = 5_000  # paid when income is above the tax-free limit

SALARY_EXEMPT_SHARE = 1 / 3  # one third of salary is exempt ...
SALARY_EXEMPT_MAX = 450_000  # ... but not more than this
RENT_EXEMPT_SHARE = 0.25  # one fourth of house rent is exempt

# ---------- Which report section counts as which income source ----------

SOURCE_OF_SECTION = {
    "salary_income": "salary",
    "rental_income": "house_rent",
    "business_income": "business",
    "agricultural_income": "agricultural",
    "other_sources_income": "other",
}

# Sections we do not tax, with the reason
NOT_TAXED_SECTIONS = {
    "capital_gain": "Capital gains are taxed separately from slab income; not included here.",
    "financial_assets_income": (
        "Interest, dividends and similar financial-asset income are excluded "
        "from taxable income by project policy."
    ),
    "unknown_credit": "Origin unknown; cannot be treated as income without verification.",
}

# (section, sub_category) pairs that are tax-free
TAX_FREE_PARTS = {
    ("business_income", "freelancing income"): "Freelancing income is treated as tax-free by project policy.",
}


# ---------- Small helpers ----------

def _section_total(section: Any) -> float:
    """Total amount of one income section. Returns 0 if it is missing."""
    if isinstance(section, dict) and isinstance(section.get("total_amount"), (int, float)):
        return float(section["total_amount"])
    return 0.0


def _tax_free_total(section: Any, sub_category: str) -> float:
    """Add up the transactions of one sub_category inside a section."""
    if not isinstance(section, dict):
        return 0.0
    total = 0.0
    for transaction in section.get("transactions") or []:
        if not isinstance(transaction, dict):
            continue
        name = str(transaction.get("sub_category") or "").strip().lower()
        amount = transaction.get("amount")
        if name == sub_category and isinstance(amount, (int, float)):
            total += amount
    # Never more than the section total
    return min(total, _section_total(section))


def _read_date(text: Any) -> date | None:
    try:
        return date.fromisoformat(str(text)[:10])
    except (TypeError, ValueError):
        return None


def _years_from_end_date(end_date: date) -> tuple[str, str]:
    """Income year is 1 July to 30 June. Assessment year is the next one."""
    start_year = end_date.year if end_date.month >= 7 else end_date.year - 1
    income_year = f"{start_year}-{start_year + 1}"
    assessment_year = f"{start_year + 1}-{start_year + 2}"
    return income_year, assessment_year


def _count_months(start_date: date, end_date: date) -> int:
    """Number of months the statements cover (at least 1)."""
    days = (end_date - start_date).days + 1
    return max(1, ceil(days / 30.4375 - 0.1))


# ---------- Tax steps ----------

def _taxable_per_source(gross_income: dict[str, float]) -> dict[str, dict[str, float]]:
    """For each source, work out the exempt part and the taxable part."""
    result = {}
    for source, gross in gross_income.items():
        exempt = 0.0
        if source == "salary":
            exempt = min(gross * SALARY_EXEMPT_SHARE, SALARY_EXEMPT_MAX)
        elif source == "house_rent":
            exempt = gross * RENT_EXEMPT_SHARE
        result[source] = {
            "gross": round(gross, 2),
            "exempt": round(exempt, 2),
            "net_taxable": round(gross - exempt, 2),
        }
    return result


def _apply_tax_steps(taxable_income: float, tax_free_limit: float) -> tuple[list[dict], float]:
    """Return (rows for each step, total tax)."""
    # First row: the tax-free part
    rows = [{
        "slab": f"First {tax_free_limit:.0f}",
        "minimum_income": 0.0,
        "maximum_income": tax_free_limit,
        "tax_rate": 0,
        "applicable_income": round(min(taxable_income, tax_free_limit), 2),
        "tax_amount": 0.0,
    }]

    income_left = max(taxable_income - tax_free_limit, 0.0)
    step_start = tax_free_limit
    total_tax = 0.0

    for step_size, rate in TAX_STEPS:
        is_last_step = step_size is None
        income_in_step = income_left if is_last_step else min(income_left, step_size)
        tax = income_in_step * rate

        rows.append({
            "slab": "Remaining Income" if is_last_step else f"Next {step_size:.0f}",
            "minimum_income": step_start,
            "maximum_income": None if is_last_step else step_start + step_size,
            "tax_rate": round(rate * 100),
            "applicable_income": round(income_in_step, 2),
            "tax_amount": round(tax, 2),
        })

        total_tax += tax
        income_left -= income_in_step
        if not is_last_step:
            step_start += step_size

    return rows, round(total_tax, 2)


def _work_out_tax(gross_income: dict[str, float], tax_free_limit: float) -> dict[str, Any]:
    """Taxable income and tax for the given income of each source."""
    per_source = _taxable_per_source(gross_income)
    taxable_income = round(sum(s["net_taxable"] for s in per_source.values()), 2)
    rows, tax_from_steps = _apply_tax_steps(taxable_income, tax_free_limit)

    # Minimum tax: only when income is above the limit but tax is too small
    minimum_tax_applied = None
    final_tax = tax_from_steps
    if taxable_income > tax_free_limit and tax_from_steps < MINIMUM_TAX:
        minimum_tax_applied = MINIMUM_TAX
        final_tax = MINIMUM_TAX

    return {
        "per_source": per_source,
        "taxable_income": taxable_income,
        "rows": rows,
        "tax_from_steps": tax_from_steps,
        "minimum_tax_applied": minimum_tax_applied,
        "final_tax": final_tax,
    }


# ---------- Main function ----------

def calculate_income_tax(
    report: dict[str, Any],
    *,
    taxpayer_category: str = "GENERAL",
    tax_already_deducted: float = 0.0,
) -> dict[str, Any]:
    """Build the income tax result from the AI report's `income_analysis`."""
    income = report.get("income_analysis") or {}
    period = (report.get("report_metadata") or {}).get("analysis_period") or {}
    start_date = _read_date(period.get("start_date"))
    end_date = _read_date(period.get("end_date"))

    # 1. Tax-free limit for this taxpayer
    if taxpayer_category not in TAX_FREE_LIMIT:
        taxpayer_category = "GENERAL"
    tax_free_limit = TAX_FREE_LIMIT[taxpayer_category]

    # 2. Gross income of each source
    gross_income = {source: 0.0 for source in SOURCE_OF_SECTION.values()}
    for section_name, source in SOURCE_OF_SECTION.items():
        gross_income[source] += _section_total(income.get(section_name))

    # 3. Take out the tax-free parts (like freelancing)
    excluded_credits = []
    for (section_name, sub_category), reason in TAX_FREE_PARTS.items():
        amount = _tax_free_total(income.get(section_name), sub_category)
        if amount > 0:
            gross_income[SOURCE_OF_SECTION[section_name]] -= amount
            excluded_credits.append({
                "category": sub_category.upper().replace(" ", "_"),
                "amount": round(amount, 2),
                "reason": reason,
            })

    # 4. List the sections we do not tax at all
    for section_name, reason in NOT_TAXED_SECTIONS.items():
        amount = _section_total(income.get(section_name))
        if amount > 0:
            excluded_credits.append({
                "category": section_name.upper(),
                "amount": round(amount, 2),
                "reason": reason,
            })

    # 5. Find the years and months covered
    missing_information = []
    months = None
    income_year = assessment_year = None
    if start_date and end_date and end_date >= start_date:
        months = _count_months(start_date, end_date)
        income_year, assessment_year = _years_from_end_date(end_date)
    else:
        missing_information.append("Valid statement start/end dates (needed for income year and annualization).")

    has_income = sum(gross_income.values()) > 0
    if not has_income:
        missing_information.append("No taxable income identified in the statements.")

    # 6. Work out the tax
    result = _work_out_tax(gross_income, tax_free_limit)

    # 7. If statements cover less than 12 months, also estimate a full year
    annual_estimate = {"applicable": False, "annual_taxable_income": None, "annual_estimated_tax": None}
    if months and months < 12:
        scale = 12 / months
        full_year = _work_out_tax({s: amount * scale for s, amount in gross_income.items()}, tax_free_limit)
        annual_estimate = {
            "applicable": True,
            "annual_taxable_income": full_year["taxable_income"],
            "annual_estimated_tax": full_year["final_tax"],
        }

    # 8. Subtract the tax that was already paid
    if has_income:
        status = "ESTIMATED"
        estimated_tax = result["final_tax"]
        net_tax_payable = round(max(estimated_tax - tax_already_deducted, 0.0), 2)
    else:
        status = "INSUFFICIENT_INFORMATION"
        estimated_tax = None
        net_tax_payable = None

    return {
        "income_year": income_year,
        "assessment_year": assessment_year,
        "months_covered": months,
        "taxpayer_category_assumed": taxpayer_category,
        "tax_free_threshold_used": tax_free_limit,
        "taxable_income_sources": result["per_source"],
        "total_taxable_income": result["taxable_income"],
        "excluded_credits": excluded_credits,
        "slab_breakdown": result["rows"],
        "tax_before_minimum": result["tax_from_steps"],
        "minimum_tax_applied": result["minimum_tax_applied"],
        "estimated_income_tax": estimated_tax,
        "tax_already_deducted": tax_already_deducted,
        "net_tax_payable": net_tax_payable,
        "annualized_estimate": annual_estimate,
        "status": status,
        "is_estimate_only": True,
        "notes": [
            "Estimate only; not the actual tax liability.",
            "Bank interest, dividends, loans, transfers, refunds and unknown credits are excluded.",
            "No investment rebate or net-wealth surcharge applied.",
        ],
        "missing_information": missing_information,
    }
