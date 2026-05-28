"""Day 27 payroll schema tests."""
from __future__ import annotations

import pytest

from payroll_schema import PayrollInputError, parse_inputs


def _good() -> dict:
    return {
        "company_name": "Test Ltd",
        "prior_period_label": "2026-03",
        "current_period_label": "2026-04",
        "base_currency": "GBP",
        "prior_run": [
            {"employee_id": "E1", "name": "Alice", "department": "Eng",
             "role": "engineer", "gross_pay": 5000, "employer_ni": 600,
             "employer_pension": 150, "income_tax": 900, "employee_ni": 350, "net_pay": 3750},
        ],
        "current_run": [
            {"employee_id": "E1", "name": "Alice", "department": "Eng",
             "role": "engineer", "gross_pay": 5100, "employer_ni": 612,
             "employer_pension": 153, "income_tax": 920, "employee_ni": 360, "net_pay": 3820},
        ],
    }


def test_valid_round_trip():
    p = parse_inputs(_good())
    assert p.company_name == "Test Ltd"
    assert len(p.prior_run) == 1
    assert len(p.current_run) == 1


def test_rejects_non_dict():
    with pytest.raises(PayrollInputError):
        parse_inputs(["nope"])  # type: ignore[arg-type]


def test_rejects_bad_currency():
    bad = _good(); bad["base_currency"] = "JPY"
    with pytest.raises(PayrollInputError):
        parse_inputs(bad)


def test_rejects_empty_prior():
    bad = _good(); bad["prior_run"] = []
    with pytest.raises(PayrollInputError):
        parse_inputs(bad)


def test_rejects_empty_current():
    bad = _good(); bad["current_run"] = []
    with pytest.raises(PayrollInputError):
        parse_inputs(bad)


def test_rejects_missing_employee_id():
    bad = _good()
    bad["current_run"][0]["employee_id"] = ""
    with pytest.raises(PayrollInputError):
        parse_inputs(bad)


def test_rejects_duplicate_ids():
    bad = _good()
    bad["current_run"] = bad["current_run"] + bad["current_run"]
    with pytest.raises(PayrollInputError):
        parse_inputs(bad)


def test_rejects_too_many_employees():
    bad = _good()
    bad["current_run"] = [
        {"employee_id": f"E{i}", "gross_pay": 100} for i in range(1500)]
    with pytest.raises(PayrollInputError):
        parse_inputs(bad)


def test_employee_total_employer_cost():
    p = parse_inputs(_good())
    e = p.current_run[0]
    assert abs(e.total_employer_cost() - (5100 + 612 + 153)) < 1e-6


def test_round_trip_to_dict():
    p = parse_inputs(_good())
    d = p.to_dict()
    assert len(d["prior_run"]) == 1
    assert d["base_currency"] == "GBP"
