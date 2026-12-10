from app.services.income_tax import calculate_income_tax


def report(**amounts):
    income = {k: {"total_amount": v} for k, v in amounts.items()}
    return {
        "report_metadata": {"analysis_period": {"start_date": "2025-07-01", "end_date": "2026-06-30"}},
        "income_analysis": income,
    }


def test_business_income_slabs():
    r = calculate_income_tax(report(business_income=600_000))
    assert r["estimated_income_tax"] == 20_000
    assert r["status"] == "ESTIMATED"


def test_salary_exemption_and_minimum_tax():
    r = calculate_income_tax(report(salary_income=650_000))
    # exempt 216,666.67 -> taxable 433,333.33 -> 33,333.33 over 400,000 at 10% = 3,333 -> minimum 5,000
    assert r["total_taxable_income"] == 433_333.33
    assert r["estimated_income_tax"] == 5_000


def test_rent_deduction():
    r = calculate_income_tax(report(rental_income=400_000))
    assert r["total_taxable_income"] == 300_000
    assert r["estimated_income_tax"] == 0.0


def test_interest_excluded():
    r = calculate_income_tax(report(financial_assets_income=900_000))
    assert r["total_taxable_income"] == 0
    assert r["status"] == "INSUFFICIENT_INFORMATION"


def test_upper_slabs_and_thresholds():
    r = calculate_income_tax(report(business_income=1_200_000))
    # 300k*10% + 400k*15% + 100k*20% = 110,000
    assert r["estimated_income_tax"] == 110_000
    assert [x["tax_rate"] for x in r["slab_breakdown"]][:4] == [0, 10, 15, 20]
    f = calculate_income_tax(report(business_income=450_000), taxpayer_category="FEMALE")
    assert f["tax_free_threshold_used"] == 450_000 and f["estimated_income_tax"] == 0


def test_tax_already_deducted():
    r = calculate_income_tax(report(business_income=600_000), tax_already_deducted=5_000)
    assert r["net_tax_payable"] == 15_000


def test_freelancing_income_is_tax_free():
    rep = report(business_income=500_000)
    rep["income_analysis"]["business_income"]["transactions"] = [
        {"amount": 300_000, "sub_category": "Freelancing Income"},
        {"amount": 200_000, "sub_category": "Shop Business Profit"},
    ]
    r = calculate_income_tax(rep)
    assert r["taxable_income_sources"]["business"]["gross"] == 200_000
    assert any(e["category"] == "FREELANCING_INCOME" and e["amount"] == 300_000 for e in r["excluded_credits"])
