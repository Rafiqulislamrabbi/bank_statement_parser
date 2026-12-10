"""Shapes the AI report plus the computed tax into the public API response."""
from typing import Any

# income_analysis key -> label in income_breakdown (always listed, in this order)
INCOME_LABELS = {
    "salary_income": "Salary",
    "rental_income": "House Rent",
    "business_income": "Business Income",
    "agricultural_income": "Agricultural Income",
    "capital_gain": "Capital Gain",
    "financial_assets_income": "Financial Assets Income",
    "other_sources_income": "Other Income",
}
# income_tax source -> taxable_income_summary key
SUMMARY_KEYS = {
    "salary": "salary",
    "house_rent": "house_rent",
    "business": "business_income",
    "agricultural": "agricultural",
    "other": "other_income",
}


def _num(value: Any) -> float:
    return float(value) if isinstance(value, (int, float)) else 0.0


def _section_total(section: Any) -> float:
    return _num(section.get("total_amount")) if isinstance(section, dict) else 0.0




def _label(category: Any) -> str:
    return str(category or "Other").replace("_", " ").title().replace(" And ", " and ")


def _taxable_summary(tax: dict[str, Any]) -> dict[str, Any]:
    sources = tax.get("taxable_income_sources") or {}
    free = sum(
        _num(e.get("amount"))
        for e in tax.get("excluded_credits") or []
        if e.get("category") == "FREELANCING_INCOME"
    )
    summary: dict[str, Any] = {}
    for source, key in SUMMARY_KEYS.items():
        s = sources.get(source) or {}
        gross, exempt = _num(s.get("gross")), _num(s.get("exempt"))
        if source == "business":  # freelancing is tax-free: show it as exempt
            gross, exempt = gross + free, exempt + free
        summary[key] = {
            "gross_income": round(gross, 2),
            "exempt_amount": round(exempt, 2),
            "taxable_amount": round(_num(s.get("net_taxable")), 2),
        }
    summary["total"] = {
        "gross_income": round(sum(v["gross_income"] for v in summary.values()), 2),
        "exempt_amount": round(sum(v["exempt_amount"] for v in summary.values()), 2),
        "taxable_income": round(sum(v["taxable_amount"] for v in summary.values()), 2),
    }
    return summary


def build_response(report: dict[str, Any], tax: dict[str, Any]) -> dict[str, Any]:
    income = report.get("income_analysis") or {}
    expense = report.get("expense_analysis") or {}
    fin = report.get("financial_summary") or {}

    income_breakdown = [
        {"source": label, "amount": round(_section_total(income.get(key)), 2)}
        for key, label in INCOME_LABELS.items()
    ]
    unknown = _section_total(income.get("unknown_credit"))
    if unknown > 0:
        income_breakdown.append({"source": "Unknown Credit", "amount": round(unknown, 2)})

    expense_breakdown = []
    tx_count = 0
    for cat in expense.get("categories") or []:
        if not isinstance(cat, dict):
            continue
        expense_breakdown.append(
            {"category": _label(cat.get("category")), "amount": round(_num(cat.get("total_amount")), 2)}
        )
        tx_count += len(cat.get("transactions") or [])
    for key in list(INCOME_LABELS) + ["unknown_credit"]:
        section = income.get(key)
        if isinstance(section, dict):
            tx_count += len(section.get("transactions") or [])

    total_income = round(sum(i["amount"] for i in income_breakdown), 2)
    total_expenses = round(_num(expense.get("total_expenses")) or sum(e["amount"] for e in expense_breakdown), 2)
    transfers = _num(fin.get("total_internal_transfers"))
    summary = _taxable_summary(tax)
    taxable = summary["total"]["taxable_income"]
    threshold = _num(tax.get("tax_free_threshold_used"))
    estimated = tax.get("estimated_income_tax")

    return {
        "total_income": total_income,
        "total_taxable_income": taxable,
        "total_tax_amount": round(_num(tax.get("net_tax_payable")), 2),
        "financial_overview": {
            "total_income": total_income,
            "total_expenses": total_expenses,
            "total_internal_transfers": transfers,
            "net_cash_flow": round(total_income - total_expenses, 2),
            "total_transactions": tx_count,
        },
        "income_breakdown": income_breakdown,
        "expense_breakdown": expense_breakdown,
        "taxable_income_summary": summary,
        "tax_calculation": {
            "tax_year": tax.get("income_year"),
            "assessment_year": tax.get("assessment_year"),
            "taxpayer_category": tax.get("taxpayer_category_assumed"),
            "currency": "BDT",
            "taxable_income": taxable,
            "tax_free_threshold": threshold,
            "income_above_threshold": round(max(taxable - threshold, 0.0), 2),
            "tax_slabs": tax.get("slab_breakdown") or [],
            "gross_tax_payable": tax.get("tax_before_minimum"),
            "investment_tax_rebate": 0,
            "tax_after_rebate": tax.get("tax_before_minimum"),
            "minimum_tax": _num(tax.get("minimum_tax_applied")),
            "tax_already_deducted": tax.get("tax_already_deducted"),
            "total_income_tax_payable": tax.get("net_tax_payable"),
            "calculation_status": tax.get("status"),
        },
        "summary": {
            "total_income": total_income,
            "total_expenses": total_expenses,
            "total_taxable_income": taxable,
            "estimated_tax": estimated,
            "net_tax_payable": tax.get("net_tax_payable"),
        },
    }
