"""Day 27. Payroll CSV writers."""
from __future__ import annotations

import csv
from pathlib import Path


def _safe(v):
    if v is None: return ""
    s = str(v)
    if s and s[0] in ("=", "+", "-", "@"):
        return "'" + s
    return s


def write_variances_csv(result, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cols = ["kind", "employee_id", "employee_name", "department",
            "impact_gross", "impact_employer_cost", "detail"]
    with out_path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for v in result.variances:
            w.writerow([_safe(getattr(v, c)) for c in cols])
    return out_path


def write_departments_csv(result, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cols = ["department", "prior_headcount", "current_headcount",
            "headcount_delta", "prior_employer_cost",
            "current_employer_cost", "cost_delta"]
    with out_path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for d in result.department_rollups:
            w.writerow([_safe(d.department), d.prior_headcount,
                         d.current_headcount, d.headcount_delta,
                         d.prior_employer_cost, d.current_employer_cost,
                         d.cost_delta])
    return out_path


def write_narrative_csv(narrative, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["section", "content"])
        w.writerow(["headline", _safe(narrative.headline)])
        w.writerow(["summary", _safe(narrative.summary)])
        for k, v in (narrative.drivers or {}).items():
            w.writerow([f"driver_{k}", _safe(v)])
        for i, a in enumerate(narrative.actions, start=1):
            w.writerow([f"action_{i}", _safe(a)])
    return out_path
