from app.services.income_tax import calculate_income_tax
from app.services.response_builder import build_response


def test_response_shape_and_freelancing():
    report = {
        "report_metadata": {"analysis_period": {"start_date": "2025-07-01", "end_date": "2026-06-30"}},
        "income_analysis": {
            "salary_income": {"total_amount": 150_000, "transactions": [
                {"date": "2026-01-01", "amount": 150_000, "bank_account": "Trust", "description": "Salary",
                 "sub_category": "Basic Salary"}]},
            "business_income": {"total_amount": 100_000, "transactions": [
                {"amount": 60_000, "sub_category": "Freelancing Income"},
                {"amount": 40_000, "sub_category": "Shop Business Profit"}]},
        },
        "expense_analysis": {"total_expenses": 500, "categories": [
            {"category": "FOOD_AND_GROCERIES", "total_amount": 500, "transactions": [
                {"date": "2026-01-02", "amount": 500, "bank_account": "BRAC", "description": "Grocery"}]}]},
        "internal_transfer_analysis": {"total_internal_transfer_sent": 10},
    }
    tax = calculate_income_tax(report)
    r = build_response(report, tax)
    assert list(r) == ["total_income", "total_taxable_income", "total_tax_amount", "financial_overview", "income_breakdown", "expense_breakdown",
                       "taxable_income_summary", "tax_calculation", "summary"]
    assert r["taxable_income_summary"]["business_income"] == {
        "gross_income": 100_000, "exempt_amount": 60_000, "taxable_amount": 40_000}
    assert r["taxable_income_summary"]["total"]["gross_income"] == 250_000
    tc = r["tax_calculation"]
    assert tc["tax_year"] == "2025-2026" and tc["assessment_year"] == "2026-2027"
    assert len(tc["tax_slabs"]) == 6 and tc["total_income_tax_payable"] == 0
    assert tc["calculation_status"] == "ESTIMATED"
    assert r["income_breakdown"][0] == {"source": "Salary", "amount": 150_000}
    assert r["expense_breakdown"] == [{"category": "Food and Groceries", "amount": 500.0}]
    fo = r["financial_overview"]
    assert fo["total_income"] == 250_000 and fo["total_expenses"] == 500 and fo["total_transactions"] == 4
    assert fo["net_cash_flow"] == 249_500
