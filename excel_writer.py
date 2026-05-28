"""Day 27. Payroll variance Excel writer."""
from __future__ import annotations

import datetime as dt
import logging
import re
from io import BytesIO
from pathlib import Path

from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

log = logging.getLogger(__name__)

INK = "FF1B2735"
BLUE = "FF3B6EA8"
TEAL = "FF2A7B7A"
RED = "FFB94343"
GREEN = "FF3F8F58"
GBP_FMT = '"GBP "#,##0;[Red]-"GBP "#,##0'

THIN = Font(name="Calibri", size=10, color=INK)
BOLD = Font(name="Calibri", size=10, bold=True, color=INK)
H1 = Font(name="Calibri", size=18, bold=True, color="FFFFFFFF")
SMALL = Font(name="Arial", size=9, bold=True, color="FFFFFFFF")

INK_FILL = PatternFill("solid", fgColor=INK)
BLUE_FILL = PatternFill("solid", fgColor=BLUE)
RED_FILL = PatternFill("solid", fgColor=RED)
GREEN_FILL = PatternFill("solid", fgColor=GREEN)

KIND_FILL = {
    "new_starter":    GREEN_FILL,
    "leaver":         RED_FILL,
    "salary_change":  PatternFill("solid", fgColor="FFC28A1F"),
    "overtime":       PatternFill("solid", fgColor="FFE5A35B"),
    "bonus":          PatternFill("solid", fgColor="FF1E6E63"),
    "nic_threshold":  PatternFill("solid", fgColor="FF5F4B8B"),
    "pension_change": PatternFill("solid", fgColor="FF6B7280"),
    "other":          PatternFill("solid", fgColor="FFC8D0D8"),
}


def _slug(s: str) -> str:
    s = (s or "").strip().lower()
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s or "company"


def _autosize(ws, max_col: int) -> None:
    for col_idx in range(1, max_col + 1):
        letter = get_column_letter(col_idx)
        longest = 0
        for cell in ws[letter]:
            v = cell.value
            if v is None: continue
            longest = max(longest, len(str(v)))
        ws.column_dimensions[letter].width = min(max(12, longest + 2), 60)


def _set_row(ws, row, values, font=None, fill=None, fmts=None):
    for i, v in enumerate(values, 1):
        c = ws.cell(row=row, column=i, value=v)
        if font: c.font = font
        if fill: c.fill = fill
        if fmts and i - 1 < len(fmts) and fmts[i - 1]:
            c.number_format = fmts[i - 1]


def _write_summary(wb, analysis, charts):
    ws = wb.active
    ws.title = "Summary"
    r = analysis.result
    n = analysis.commentary

    ws.merge_cells("A1:E1")
    c = ws.cell(row=1, column=1,
                 value=f"PAYROLL VARIANCE  /  {r.company_name}")
    c.font = H1; c.fill = INK_FILL
    c.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 30

    ws.cell(row=2, column=1,
             value=f"Prior period: {r.prior_period_label or 'n/a'}").font = BOLD
    ws.cell(row=2, column=3,
             value=f"Current period: {r.current_period_label or 'n/a'}").font = BOLD
    ws.cell(row=3, column=1,
             value=f"Generated {dt.datetime.now().strftime('%Y-%m-%d %H:%M')}").font = THIN

    rows = [
        ("Headcount", f"{r.prior_headcount} -> {r.current_headcount} ({r.headcount_delta:+d})"),
        ("Gross pay total", f"{r.base_currency} {r.gross_delta:+,.0f}"),
        ("Employer cost total", f"{r.base_currency} {r.employer_cost_delta:+,.0f}"),
        ("Employer cost % delta",
         f"{r.employer_cost_delta_pct*100:+.1f}%" if r.employer_cost_delta_pct is not None else "n/a"),
        ("Variances detected", sum(r.variance_counts.values())),
    ]
    for i, (k, v) in enumerate(rows, start=5):
        ws.cell(row=i, column=1, value=k).font = BOLD
        ws.cell(row=i, column=2, value=v).font = THIN

    if n:
        ws.cell(row=12, column=1, value="HEADLINE").font = SMALL
        ws.cell(row=12, column=1).fill = INK_FILL
        ws.merge_cells("A13:E13")
        hcell = ws.cell(row=13, column=1, value=n.headline)
        hcell.font = BOLD
        hcell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[13].height = 32

        ws.cell(row=15, column=1, value="SUMMARY").font = SMALL
        ws.cell(row=15, column=1).fill = INK_FILL
        ws.merge_cells("A16:E16")
        scell = ws.cell(row=16, column=1, value=n.summary)
        scell.font = THIN
        scell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[16].height = 70

    row = 19
    for key, label in (("bridge", "Employer cost bridge"),
                        ("department", "Department breakdown"),
                        ("kinds", "Variances by kind")):
        path = charts.get(key)
        if path and path.exists():
            ws.cell(row=row, column=1, value=label).font = BOLD
            row += 1
            try:
                img = XLImage(BytesIO(path.read_bytes()))
                img.width = 660; img.height = 290
                ws.add_image(img, f"A{row}")
                row += 17
            except Exception as e:
                log.warning("embed failed: %s", e); row += 2
    _autosize(ws, 5)


def _write_variances(wb, analysis):
    ws = wb.create_sheet("Variances")
    headers = ["Kind", "Employee ID", "Employee name", "Department",
                "Impact gross", "Impact employer cost", "Detail"]
    _set_row(ws, 1, headers, font=SMALL, fill=INK_FILL)
    for i, v in enumerate(analysis.result.variances, start=2):
        _set_row(ws, i,
                  [v.kind, v.employee_id, v.employee_name, v.department,
                   v.impact_gross, v.impact_employer_cost, v.detail],
                  font=THIN, fmts=[None, None, None, None, GBP_FMT, GBP_FMT, None])
        cell = ws.cell(row=i, column=1)
        fill = KIND_FILL.get(v.kind)
        if fill:
            cell.fill = fill
            cell.font = Font(name="Calibri", size=10, color="FFFFFFFF",
                              bold=True)
    _autosize(ws, len(headers))


def _write_departments(wb, analysis):
    ws = wb.create_sheet("Departments")
    headers = ["Department", "Prior headcount", "Current headcount",
                "Headcount delta", "Prior employer cost",
                "Current employer cost", "Cost delta"]
    _set_row(ws, 1, headers, font=SMALL, fill=INK_FILL)
    for i, d in enumerate(analysis.result.department_rollups, start=2):
        _set_row(ws, i,
                  [d.department, d.prior_headcount, d.current_headcount,
                   d.headcount_delta, d.prior_employer_cost,
                   d.current_employer_cost, d.cost_delta],
                  font=THIN,
                  fmts=[None, None, None, None, GBP_FMT, GBP_FMT, GBP_FMT])
    _autosize(ws, len(headers))


def _write_narrative(wb, analysis):
    ws = wb.create_sheet("Narrative")
    n = analysis.commentary
    if not n:
        ws.cell(row=1, column=1, value="No narrative drafted.").font = THIN
        return
    ws.merge_cells("A1:C1")
    c = ws.cell(row=1, column=1, value="PAYROLL VARIANCE NARRATIVE")
    c.font = H1; c.fill = INK_FILL
    c.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 28

    row = 3
    sections = [
        ("HEADLINE", n.headline),
        ("SUMMARY", n.summary),
    ]
    for k, v in (n.drivers or {}).items():
        sections.append((k.upper().replace("_", " "), v))
    sections.append(("ACTIONS", "\n".join(f"- {a}" for a in n.actions)))
    for heading, body in sections:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=3)
        h = ws.cell(row=row, column=1, value=heading)
        h.font = SMALL; h.fill = INK_FILL
        row += 1
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=3)
        b = ws.cell(row=row, column=1, value=body)
        b.font = THIN
        b.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[row].height = 50
        row += 2
    for col, w in zip("ABC", (35, 35, 35)):
        ws.column_dimensions[col].width = w


def _write_inputs(wb, analysis):
    ws = wb.create_sheet("Inputs")
    _set_row(ws, 1, ["Key", "Value"], font=SMALL, fill=INK_FILL)
    d = analysis.inputs.to_dict()
    row = 2
    for k, v in d.items():
        if isinstance(v, (list, dict)):
            v = f"<{type(v).__name__} of {len(v)} items>"
        _set_row(ws, row, [k, v], font=THIN); row += 1
    _autosize(ws, 2)


def write_workbook(analysis, out_dir: Path,
                   charts: dict[str, Path] | None = None) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    slug = _slug(analysis.result.company_name)
    period_slug = _slug(analysis.result.current_period_label or "period")
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M")
    out = out_dir / f"payroll_{slug}_{period_slug}_{stamp}.xlsx"
    wb = Workbook()
    _write_summary(wb, analysis, charts or {})
    _write_variances(wb, analysis)
    _write_departments(wb, analysis)
    _write_narrative(wb, analysis)
    _write_inputs(wb, analysis)
    wb.save(out)
    return out
