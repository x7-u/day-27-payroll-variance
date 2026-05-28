"""Day 27 payroll engine tests."""
from __future__ import annotations

from payroll_engine import compute
from payroll_schema import parse_inputs


def _emp(eid, name="X", dept="Eng", gross=5000, ot=0, bonus=0,
          ni=600, pension=150):
    return {
        "employee_id": eid, "name": name, "department": dept,
        "role": "engineer",
        "gross_pay": gross, "overtime": ot, "bonus": bonus,
        "employer_ni": ni, "employer_pension": pension,
        "income_tax": 800, "employee_ni": 300, "net_pay": gross - 800 - 300,
    }


def _make(prior, current):
    return parse_inputs({
        "company_name": "Test", "prior_period_label": "2026-03",
        "current_period_label": "2026-04", "base_currency": "GBP",
        "prior_run": prior, "current_run": current,
    })


def test_new_starter_detected():
    inp = _make([_emp("A")], [_emp("A"), _emp("B")])
    res = compute(inp)
    starters = [v for v in res.variances if v.kind == "new_starter"]
    assert len(starters) == 1
    assert starters[0].employee_id == "B"


def test_leaver_detected():
    inp = _make([_emp("A"), _emp("B")], [_emp("A")])
    res = compute(inp)
    leavers = [v for v in res.variances if v.kind == "leaver"]
    assert len(leavers) == 1
    assert leavers[0].employee_id == "B"


def test_salary_change_detected():
    """1% rise must trigger."""
    inp = _make([_emp("A", gross=5000)], [_emp("A", gross=5100)])
    res = compute(inp)
    changes = [v for v in res.variances if v.kind == "salary_change"]
    assert len(changes) == 1


def test_salary_micro_change_ignored():
    """0.1% rise must not trigger (below threshold)."""
    inp = _make([_emp("A", gross=5000)], [_emp("A", gross=5005)])
    res = compute(inp)
    changes = [v for v in res.variances if v.kind == "salary_change"]
    assert len(changes) == 0


def test_overtime_detected():
    inp = _make([_emp("A", ot=0)], [_emp("A", ot=400)])
    res = compute(inp)
    ots = [v for v in res.variances if v.kind == "overtime"]
    assert len(ots) == 1
    assert abs(ots[0].impact_employer_cost - 400) < 1e-6


def test_bonus_detected():
    inp = _make([_emp("A", bonus=0)], [_emp("A", bonus=1200)])
    res = compute(inp)
    bs = [v for v in res.variances if v.kind == "bonus"]
    assert len(bs) == 1


def test_pension_change_detected():
    inp = _make(
        [_emp("A", pension=150)],
        [_emp("A", pension=250)],
    )
    res = compute(inp)
    ps = [v for v in res.variances if v.kind == "pension_change"]
    assert len(ps) == 1
    assert abs(ps[0].impact_employer_cost - 100) < 1e-6


def test_nic_threshold_change_detected():
    """Large ratio shift triggers NIC variance."""
    prior = [_emp("A", gross=5000, ni=600)]  # 12% ratio
    current = [_emp("A", gross=5000, ni=900)]  # 18% ratio
    inp = _make(prior, current)
    res = compute(inp)
    nics = [v for v in res.variances if v.kind == "nic_threshold"]
    assert len(nics) == 1


def test_department_rollup_split():
    prior = [_emp("A", dept="Eng"), _emp("B", dept="Sales")]
    current = [_emp("A", dept="Eng"), _emp("B", dept="Sales"), _emp("C", dept="Sales")]
    res = compute(_make(prior, current))
    by_name = {d.department: d for d in res.department_rollups}
    assert by_name["Eng"].prior_headcount == 1
    assert by_name["Sales"].current_headcount == 2
    assert by_name["Sales"].headcount_delta == 1


def test_totals_correct():
    inp = _make([_emp("A"), _emp("B")], [_emp("A")])
    res = compute(inp)
    assert res.prior_headcount == 2
    assert res.current_headcount == 1
    assert res.headcount_delta == -1
    # Both employees had gross 5000
    assert res.prior_gross_total == 10000
    assert res.current_gross_total == 5000


def test_employer_cost_delta_pct():
    inp = _make([_emp("A")], [_emp("A", gross=5500)])
    res = compute(inp)
    assert res.employer_cost_delta_pct is not None
    assert res.employer_cost_delta_pct > 0


def test_variance_counts_match():
    inp = _make([_emp("A"), _emp("B")], [_emp("A"), _emp("C")])
    res = compute(inp)
    # A unchanged, B left, C joined
    assert res.variance_counts["new_starter"] == 1
    assert res.variance_counts["leaver"] == 1
