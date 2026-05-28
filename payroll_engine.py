"""Day 27. Payroll variance engine.

Classifies variances into:
  - new_starter:   in current, not in prior
  - leaver:        in prior, not in current
  - salary_change: in both with gross_pay delta beyond a threshold
  - overtime:      delta in overtime column
  - bonus:         delta in bonus column
  - nic_threshold: delta in employer_ni outside the proportional band
  - pension_change:delta in employer_pension column
  - other:         catch-all (small movements)
"""
from __future__ import annotations

from dataclasses import dataclass, field

from payroll_schema import Employee, PayrollInput

VARIANCE_KINDS = (
    "new_starter", "leaver", "salary_change",
    "overtime", "bonus", "nic_threshold", "pension_change", "other",
)


@dataclass
class Variance:
    kind: str
    employee_id: str
    employee_name: str
    department: str
    impact_gross: float    # delta on gross pay (positive = current higher)
    impact_employer_cost: float
    detail: str = ""

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "employee_id": self.employee_id,
            "employee_name": self.employee_name,
            "department": self.department,
            "impact_gross": self.impact_gross,
            "impact_employer_cost": self.impact_employer_cost,
            "detail": self.detail,
        }


@dataclass
class DepartmentRollup:
    department: str
    prior_headcount: int = 0
    current_headcount: int = 0
    prior_employer_cost: float = 0.0
    current_employer_cost: float = 0.0

    @property
    def headcount_delta(self) -> int:
        return self.current_headcount - self.prior_headcount

    @property
    def cost_delta(self) -> float:
        return self.current_employer_cost - self.prior_employer_cost

    def to_dict(self) -> dict:
        return {
            "department": self.department,
            "prior_headcount": self.prior_headcount,
            "current_headcount": self.current_headcount,
            "headcount_delta": self.headcount_delta,
            "prior_employer_cost": self.prior_employer_cost,
            "current_employer_cost": self.current_employer_cost,
            "cost_delta": self.cost_delta,
        }


@dataclass
class PayrollResult:
    company_name: str
    prior_period_label: str
    current_period_label: str
    base_currency: str

    prior_headcount: int = 0
    current_headcount: int = 0
    prior_gross_total: float = 0.0
    current_gross_total: float = 0.0
    prior_employer_cost_total: float = 0.0
    current_employer_cost_total: float = 0.0

    variances: list[Variance] = field(default_factory=list)
    variance_counts: dict[str, int] = field(default_factory=dict)
    variance_impact: dict[str, float] = field(default_factory=dict)

    department_rollups: list[DepartmentRollup] = field(default_factory=list)

    @property
    def headcount_delta(self) -> int:
        return self.current_headcount - self.prior_headcount

    @property
    def gross_delta(self) -> float:
        return self.current_gross_total - self.prior_gross_total

    @property
    def employer_cost_delta(self) -> float:
        return self.current_employer_cost_total - self.prior_employer_cost_total

    @property
    def employer_cost_delta_pct(self) -> float | None:
        if self.prior_employer_cost_total <= 0:
            return None
        return self.employer_cost_delta / self.prior_employer_cost_total

    def to_dict(self) -> dict:
        return {
            "company_name": self.company_name,
            "prior_period_label": self.prior_period_label,
            "current_period_label": self.current_period_label,
            "base_currency": self.base_currency,
            "prior_headcount": self.prior_headcount,
            "current_headcount": self.current_headcount,
            "headcount_delta": self.headcount_delta,
            "prior_gross_total": self.prior_gross_total,
            "current_gross_total": self.current_gross_total,
            "gross_delta": self.gross_delta,
            "prior_employer_cost_total": self.prior_employer_cost_total,
            "current_employer_cost_total": self.current_employer_cost_total,
            "employer_cost_delta": self.employer_cost_delta,
            "employer_cost_delta_pct": self.employer_cost_delta_pct,
            "variances": [v.to_dict() for v in self.variances],
            "variance_counts": self.variance_counts,
            "variance_impact": self.variance_impact,
            "department_rollups": [d.to_dict() for d in self.department_rollups],
        }


SALARY_CHANGE_MIN_PCT = 0.005       # 0.5% threshold to be material
NIC_EXPECTED_RATIO_TOLERANCE = 0.02 # 2pp tolerance on employer NI / gross ratio


def compute(inp: PayrollInput) -> PayrollResult:
    prior_by_id = {e.employee_id: e for e in inp.prior_run}
    cur_by_id = {e.employee_id: e for e in inp.current_run}

    variances: list[Variance] = []

    # Starters
    for eid, cur in cur_by_id.items():
        if eid not in prior_by_id:
            variances.append(Variance(
                kind="new_starter",
                employee_id=eid, employee_name=cur.name,
                department=cur.department,
                impact_gross=cur.gross_pay,
                impact_employer_cost=cur.total_employer_cost(),
                detail=f"New starter, {cur.role or 'role n/a'} in {cur.department or 'dept n/a'}.",
            ))

    # Leavers
    for eid, prior in prior_by_id.items():
        if eid not in cur_by_id:
            variances.append(Variance(
                kind="leaver",
                employee_id=eid, employee_name=prior.name,
                department=prior.department,
                impact_gross=-prior.gross_pay,
                impact_employer_cost=-prior.total_employer_cost(),
                detail=f"Leaver, {prior.role or 'role n/a'} in {prior.department or 'dept n/a'}.",
            ))

    # Matched employees
    for eid, cur in cur_by_id.items():
        prior = prior_by_id.get(eid)
        if prior is None:
            continue

        # Compute base gross delta (excluding overtime / bonus)
        prior_base = prior.gross_pay - prior.overtime - prior.bonus
        cur_base = cur.gross_pay - cur.overtime - cur.bonus
        base_delta = cur_base - prior_base
        base_pct = (base_delta / prior_base) if prior_base else 0.0

        if prior_base > 0 and abs(base_pct) >= SALARY_CHANGE_MIN_PCT:
            variances.append(Variance(
                kind="salary_change",
                employee_id=eid, employee_name=cur.name,
                department=cur.department,
                impact_gross=base_delta,
                impact_employer_cost=base_delta * (1 + 0.138),  # rough employer-cost uplift
                detail=f"Base pay moved {base_pct*100:+.1f}% "
                        f"({prior_base:,.2f} to {cur_base:,.2f}).",
            ))

        # Overtime
        ot_delta = cur.overtime - prior.overtime
        if abs(ot_delta) > 0.01:
            variances.append(Variance(
                kind="overtime",
                employee_id=eid, employee_name=cur.name,
                department=cur.department,
                impact_gross=ot_delta, impact_employer_cost=ot_delta,
                detail=f"Overtime moved {prior.overtime:,.2f} to {cur.overtime:,.2f}.",
            ))

        # Bonus
        bn_delta = cur.bonus - prior.bonus
        if abs(bn_delta) > 0.01:
            variances.append(Variance(
                kind="bonus",
                employee_id=eid, employee_name=cur.name,
                department=cur.department,
                impact_gross=bn_delta, impact_employer_cost=bn_delta,
                detail=f"Bonus moved {prior.bonus:,.2f} to {cur.bonus:,.2f}.",
            ))

        # Pension
        pn_delta = cur.employer_pension - prior.employer_pension
        if abs(pn_delta) > 0.01:
            variances.append(Variance(
                kind="pension_change",
                employee_id=eid, employee_name=cur.name,
                department=cur.department,
                impact_gross=0.0, impact_employer_cost=pn_delta,
                detail=f"Employer pension moved {prior.employer_pension:,.2f} "
                        f"to {cur.employer_pension:,.2f}.",
            ))

        # NIC threshold (when employer_ni / gross_pay deviates by more than tolerance)
        if prior.gross_pay > 0 and cur.gross_pay > 0:
            prior_nic_ratio = prior.employer_ni / prior.gross_pay if prior.gross_pay else 0
            cur_nic_ratio = cur.employer_ni / cur.gross_pay if cur.gross_pay else 0
            if abs(cur_nic_ratio - prior_nic_ratio) > NIC_EXPECTED_RATIO_TOLERANCE:
                ni_delta = cur.employer_ni - prior.employer_ni
                variances.append(Variance(
                    kind="nic_threshold",
                    employee_id=eid, employee_name=cur.name,
                    department=cur.department,
                    impact_gross=0.0, impact_employer_cost=ni_delta,
                    detail=f"Employer NI ratio moved {prior_nic_ratio*100:.1f}% "
                            f"to {cur_nic_ratio*100:.1f}% (threshold crossed).",
                ))

    # Aggregate counts and impact
    variance_counts: dict[str, int] = {k: 0 for k in VARIANCE_KINDS}
    variance_impact: dict[str, float] = {k: 0.0 for k in VARIANCE_KINDS}
    for v in variances:
        variance_counts[v.kind] = variance_counts.get(v.kind, 0) + 1
        variance_impact[v.kind] = variance_impact.get(v.kind, 0.0) + v.impact_employer_cost

    # Department rollup
    depts: dict[str, DepartmentRollup] = {}
    for e in inp.prior_run:
        d = depts.setdefault(e.department or "Unassigned",
                              DepartmentRollup(department=e.department or "Unassigned"))
        d.prior_headcount += 1
        d.prior_employer_cost += e.total_employer_cost()
    for e in inp.current_run:
        d = depts.setdefault(e.department or "Unassigned",
                              DepartmentRollup(department=e.department or "Unassigned"))
        d.current_headcount += 1
        d.current_employer_cost += e.total_employer_cost()

    dept_list = sorted(depts.values(),
                        key=lambda x: abs(x.cost_delta), reverse=True)

    return PayrollResult(
        company_name=inp.company_name,
        prior_period_label=inp.prior_period_label,
        current_period_label=inp.current_period_label,
        base_currency=inp.base_currency,
        prior_headcount=len(inp.prior_run),
        current_headcount=len(inp.current_run),
        prior_gross_total=sum(e.gross_pay for e in inp.prior_run),
        current_gross_total=sum(e.gross_pay for e in inp.current_run),
        prior_employer_cost_total=sum(e.total_employer_cost() for e in inp.prior_run),
        current_employer_cost_total=sum(e.total_employer_cost() for e in inp.current_run),
        variances=variances,
        variance_counts=variance_counts,
        variance_impact=variance_impact,
        department_rollups=dept_list,
    )
