from __future__ import annotations
import pytest
from app.services.ingestion.normalize import (
    dedup_key,
    extract_salary_from_text,
    normalize_employment_type,
    normalize_salary,
    normalize_work_mode,
)
@pytest.mark.parametrize(
    ("low", "high", "period", "expected_low", "expected_high"),
    [
        (60000, 80000, "year", 60000, 80000),
        (5000, 6000, "month", 60000, 72000),
        (1200, 1500, "week", 62400, 78000),
        (300, 400, "day", 66000, 88000),
        (40, 50, "hour", 72800, 91000),
        (60000, 80000, None, 60000, 80000),
    ],
)
def test_salary_periods_normalize_to_annual(low, high, period, expected_low, expected_high) -> None:  # type: ignore[no-untyped-def]
    result = normalize_salary(low, high, "£", period)
    assert result is not None
    assert (result.minimum, result.maximum) == (expected_low, expected_high)
    assert result.currency == "GBP"
def test_salary_currency_symbols_and_codes() -> None:
    assert normalize_salary(50000, 60000, "€").currency == "EUR"  # type: ignore[union-attr]
    assert normalize_salary(50000, 60000, "$").currency == "USD"  # type: ignore[union-attr]
    assert normalize_salary(50000, 60000, "chf").currency == "CHF"  # type: ignore[union-attr]
    assert normalize_salary(50000, 60000, "zł").currency == "PLN"  # type: ignore[union-attr]
    assert normalize_salary(50000, 60000, "gbp").currency == "GBP"  # type: ignore[union-attr]
def test_salary_bounds_and_swap() -> None:
    assert normalize_salary(5, 8, "GBP", "year") is None
    assert normalize_salary(900000, 2_000_000, "GBP") is None
    assert normalize_salary(None, None) is None
    swapped = normalize_salary(90000, 70000, "GBP")
    assert swapped is not None and (swapped.minimum, swapped.maximum) == (70000, 90000)
def test_extract_salary_from_text() -> None:
    result = extract_salary_from_text("We pay £60,000 - £80,000 per year plus bonus")
    assert result is not None and (result.minimum, result.maximum, result.currency) == (60000, 80000, "GBP")
    short = extract_salary_from_text("Salary: €55k to €70k")
    assert short is not None and (short.minimum, short.maximum, short.currency) == (55000, 70000, "EUR")
    day = extract_salary_from_text("Rate £450 - £550 per day outside IR35")
    assert day is not None and day.period == "day" and day.minimum == 450 * 220
    trailing = extract_salary_from_text("Pay 60,000 - 75,000 GBP")
    assert trailing is not None and trailing.currency == "GBP"
def test_extract_salary_ignores_bare_numbers() -> None:
    assert extract_salary_from_text("5 - 10 years of experience, team of 20 - 30") is None
    assert extract_salary_from_text("Competitive salary") is None
    assert extract_salary_from_text(None) is None
@pytest.mark.parametrize(
    ("title", "commitment", "description", "expected"),
    [
        ("Backend Engineer", "Full-time", "", "permanent"),
        ("Backend Engineer", "Permanent", "", "permanent"),
        ("Backend Engineer", "Contract", "", "contract"),
        ("Backend Engineer", "Fixed-term", "", "contract"),
        ("Backend Engineer", "Temporary", "", "contract"),
        ("Interim Head of Data", None, "", "contract"),
        ("Freelance Designer", None, "", "freelance"),
        ("Backend Engineer", "Part-time", "", "part_time"),
        ("Software Engineering Intern", None, "", "internship"),
        ("Backend Engineer", None, "This is a 6 month contract role.", "contract"),
        ("Backend Engineer", None, "Day rate, outside IR35.", "contract"),
        ("Backend Engineer", None, "A fixed-term contract position.", "contract"),
        ("Backend Engineer", None, "You will sign an employment contract and receive benefits.", "unknown"),
        ("Backend Engineer", None, "Our contractors love us. Internal tools team.", "unknown"),
        ("Backend Engineer", None, "", "unknown"),
        ("Backend Engineer", "temporary", "This is a permanent role.", "contract"),
    ],
)
def test_employment_type_table(title, commitment, description, expected) -> None:  # type: ignore[no-untyped-def]
    assert normalize_employment_type(title, commitment, description) == expected
def test_work_mode() -> None:
    assert normalize_work_mode(None, True, "Engineer", "London", "") == "remote"
    assert normalize_work_mode(None, None, "Engineer", "Hybrid - London", "") == "hybrid"
    assert normalize_work_mode(None, True, "Engineer", "London", "hybrid working, 2 days in office") == "hybrid"
    assert normalize_work_mode(None, None, "Engineer", "London", "This is an on-site role") == "onsite"
    assert normalize_work_mode(None, None, "Remote Engineer", "UK", "") == "remote"
    assert normalize_work_mode(None, None, "Engineer", "London", "") == "unknown"
def test_dedup_key_ignores_suffix_markers_and_case() -> None:
    first = dedup_key("Acme Ltd.", "Senior Engineer (m/f/d)", "London", "GB")
    second = dedup_key("ACME", "senior engineer", "london", "GB")
    assert first == second
    assert first != dedup_key("Acme", "Senior Engineer", "Manchester", "GB")
    assert dedup_key("Acme", "Senior Engineer", None, None) == dedup_key("Acme", "Senior Engineer", "Remote", None)
