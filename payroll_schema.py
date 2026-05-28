"""Day 27. Payroll variance inputs.

Two payroll runs (current period vs prior period). Each run is a list
of employees with gross pay, employer NI, pension, tax, net pay, and a
department / role tag.
"""
from __future__ import annotations

from dataclasses import dataclass, field


class PayrollInputError(ValueError):
    pass


@dataclass
class Employee:
    employee_id: str
    name: str = ""
    department: str = ""
    role: str = ""

    gross_pay: float = 0.0
    overtime: float = 0.0
    bonus: float = 0.0
    employer_ni: float = 0.0
    employer_pension: float = 0.0
    income_tax: float = 0.0
    employee_ni: float = 0.0
    net_pay: float = 0.0

    def total_employer_cost(self) -> float:
        return self.gross_pay + self.employer_ni + self.employer_pension

    def to_dict(self) -> dict:
        return {
            "employee_id": self.employee_id,
            "name": self.name, "department": self.department,
            "role": self.role,
            "gross_pay": self.gross_pay,
            "overtime": self.overtime, "bonus": self.bonus,
            "employer_ni": self.employer_ni,
            "employer_pension": self.employer_pension,
            "income_tax": self.income_tax,
            "employee_ni": self.employee_ni,
            "net_pay": self.net_pay,
        }


@dataclass
class PayrollInput:
    company_name: str = "Untitled Co Ltd"
    prior_period_label: str = ""
    current_period_label: str = ""
    base_currency: str = "GBP"

    prior_run: list[Employee] = field(default_factory=list)
    current_run: list[Employee] = field(default_factory=list)
    notes: str = ""

    def to_dict(self) -> dict:
        return {
            "company_name": self.company_name,
            "prior_period_label": self.prior_period_label,
            "current_period_label": self.current_period_label,
            "base_currency": self.base_currency,
            "prior_run": [e.to_dict() for e in self.prior_run],
            "current_run": [e.to_dict() for e in self.current_run],
            "notes": self.notes,
        }


def _f(d: dict, key: str, default: float = 0.0) -> float:
    v = d.get(key, default)
    if v is None or v == "":
        return float(default)
    try:
        return float(v)
    except (TypeError, ValueError) as e:
        raise PayrollInputError(f"{key} not a number: {v!r}") from e


def _employee(d: dict, ctx: str) -> Employee:
    eid = str(d.get("employee_id") or "").strip()
    if not eid:
        raise PayrollInputError(f"{ctx}: employee_id required")
    return Employee(
        employee_id=eid,
        name=str(d.get("name") or "").strip()[:120],
        department=str(d.get("department") or "").strip()[:80],
        role=str(d.get("role") or "").strip()[:80],
        gross_pay=_f(d, "gross_pay", 0.0),
        overtime=_f(d, "overtime", 0.0),
        bonus=_f(d, "bonus", 0.0),
        employer_ni=_f(d, "employer_ni", 0.0),
        employer_pension=_f(d, "employer_pension", 0.0),
        income_tax=_f(d, "income_tax", 0.0),
        employee_ni=_f(d, "employee_ni", 0.0),
        net_pay=_f(d, "net_pay", 0.0),
    )


def parse_inputs(d: dict) -> PayrollInput:
    if not isinstance(d, dict):
        raise PayrollInputError(f"expected dict, got {type(d).__name__}")

    ccy = str(d.get("base_currency") or "GBP").strip().upper()
    if ccy not in {"GBP", "USD", "EUR"}:
        raise PayrollInputError(
            f"base_currency must be GBP / USD / EUR; got {ccy!r}")

    prior_raw = d.get("prior_run") or []
    cur_raw = d.get("current_run") or []
    if not isinstance(prior_raw, list) or not isinstance(cur_raw, list):
        raise PayrollInputError("prior_run and current_run must be lists")
    if not prior_raw:
        raise PayrollInputError("prior_run must contain at least one employee")
    if not cur_raw:
        raise PayrollInputError("current_run must contain at least one employee")
    if len(prior_raw) > 1000 or len(cur_raw) > 1000:
        raise PayrollInputError(
            "payroll runs capped at 1,000 employees each")

    prior_run: list[Employee] = []
    for i, e in enumerate(prior_raw, start=1):
        if not isinstance(e, dict):
            raise PayrollInputError(f"prior_run[{i}] must be a dict")
        prior_run.append(_employee(e, f"prior_run[{i}]"))

    cur_run: list[Employee] = []
    for i, e in enumerate(cur_raw, start=1):
        if not isinstance(e, dict):
            raise PayrollInputError(f"current_run[{i}] must be a dict")
        cur_run.append(_employee(e, f"current_run[{i}]"))

    # Uniqueness within each run
    prior_ids = [e.employee_id for e in prior_run]
    cur_ids = [e.employee_id for e in cur_run]
    if len(prior_ids) != len(set(prior_ids)):
        raise PayrollInputError("prior_run contains duplicate employee_ids")
    if len(cur_ids) != len(set(cur_ids)):
        raise PayrollInputError("current_run contains duplicate employee_ids")

    return PayrollInput(
        company_name=str(d.get("company_name") or "Untitled Co Ltd").strip()[:160],
        prior_period_label=str(d.get("prior_period_label") or "").strip()[:40],
        current_period_label=str(d.get("current_period_label") or "").strip()[:40],
        base_currency=ccy,
        prior_run=prior_run, current_run=cur_run,
        notes=str(d.get("notes") or "").strip()[:500],
    )
