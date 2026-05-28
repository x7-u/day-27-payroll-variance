"""Day 27. Payroll variance server. Port 1027."""
from __future__ import annotations

import argparse
import json
import logging
import logging.handlers
import os
import re
import secrets
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chart import render_all
from cost_log import CostLog
from csv_writer import write_departments_csv, write_narrative_csv, write_variances_csv
from excel_writer import write_workbook
from flask import Flask, abort, jsonify, make_response, render_template, request, send_file
from payroll_schema import PayrollInputError
from pipeline import analyse
from run_cache import RunCache
from werkzeug.utils import safe_join, secure_filename

from shared.config import DEEPSEEK_API_KEY

HERE = Path(__file__).resolve().parent
SAMPLE_DIR = HERE / "sample_data"
OUTPUTS = HERE / "outputs"
CHART_OUTPUTS = OUTPUTS / "charts"
LOGS = HERE / "logs"

SAMPLES: dict[str, dict] = {
    "growth":     {"label": "Tech scale-up. Two new starters, mid-year pay reviews."},
    "restructure":{"label": "Mid-cap with restructuring. Three leavers across ops."},
    "seasonal":   {"label": "Retailer in peak season. Heavy overtime, no headcount changes."},
    "stable":     {"label": "Mature services firm. Annual pay rise, no other movement."},
}

CSRF_COOKIE_NAME = "csrf_token"
CSRF_HEADER_NAME = "X-CSRF-Token"
MAX_REQUEST_BYTES = 512 * 1024

app = Flask(__name__,
             template_folder=str(HERE / "templates"),
             static_folder=str(HERE / "static"))
app.config["MAX_CONTENT_LENGTH"] = MAX_REQUEST_BYTES

_analyse_lock = threading.Lock()
_cost_log = CostLog(OUTPUTS / "runs.jsonl")
_run_cache = RunCache(OUTPUTS / "runs")

LOGS.mkdir(parents=True, exist_ok=True)
_handler = logging.handlers.RotatingFileHandler(
    LOGS / "server.log", maxBytes=512_000, backupCount=3, encoding="utf-8",
)
_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
logging.basicConfig(level=logging.INFO, handlers=[_handler, logging.StreamHandler()])
log = logging.getLogger("day27.server")


def _env_key_ok() -> bool:
    return bool(DEEPSEEK_API_KEY) and not DEEPSEEK_API_KEY.startswith("sk-placeholder")


def _ensure_csrf_cookie(resp):
    if not request.cookies.get(CSRF_COOKIE_NAME):
        resp.set_cookie(CSRF_COOKIE_NAME, secrets.token_urlsafe(24),
                         samesite="Strict", httponly=False,
                         secure=False, max_age=24 * 3600)
    return resp


def _csrf_check() -> bool:
    cookie = request.cookies.get(CSRF_COOKIE_NAME, "")
    header = request.headers.get(CSRF_HEADER_NAME, "")
    return bool(cookie) and secrets.compare_digest(cookie, header)


def _samples_for_template():
    return [{"id": sid, "label": meta["label"]} for sid, meta in SAMPLES.items()
            if (SAMPLE_DIR / f"sample_{sid}.json").exists()]


def _scrub_error(exc: Exception) -> str:
    raw = f"{type(exc).__name__}: {exc}".replace("\\", "/")
    raw = re.sub(r"sk-[a-zA-Z0-9_\-]{8,}", "sk-[redacted]", raw)
    raw = re.sub(r"[A-Za-z]:/[^\s]+", "[path]", raw)
    return raw[:300]


def _safe_run_id(rid: str) -> bool:
    return bool(rid) and len(rid) <= 64 and rid.replace("-", "").replace("_", "").isalnum()


@app.route("/")
def index():
    resp = make_response(render_template("index.html",
        env_key_ok=_env_key_ok(), samples=_samples_for_template()))
    return _ensure_csrf_cookie(resp)


@app.route("/api/samples/<sid>")
def api_sample(sid: str):
    sid = (sid or "").strip().lower()
    if sid not in SAMPLES:
        return jsonify(error=f"Unknown sample: {sid}"), 404
    p = SAMPLE_DIR / f"sample_{sid}.json"
    if not p.is_file():
        return jsonify(error="Sample missing"), 404
    return jsonify(json.loads(p.read_text(encoding="utf-8")))


@app.route("/api/analyse", methods=["POST"])
def api_analyse():
    if not _csrf_check():
        return jsonify(error="CSRF token missing or invalid."), 403
    if not _analyse_lock.acquire(blocking=False):
        return jsonify(error="Another analysis is already running."), 429
    try:
        body = request.get_json(silent=True) or {}
        skip_ai = bool(body.get("skip_ai") or False)
        payload = body.get("payroll") or body
        if not isinstance(payload, dict) or not payload:
            return jsonify(error="payroll payload missing"), 400
        try:
            result = analyse(payload, skip_ai=skip_ai)
        except PayrollInputError as e:
            return jsonify(error=str(e)), 422
        except Exception as e:
            log.exception("analyse failed")
            return jsonify(error=f"Internal error: {_scrub_error(e)}"), 500

        try:
            render_all(result.result, CHART_OUTPUTS / result.run_id)
        except Exception:
            log.exception("chart render failed")

        out_payload = result.to_dict()
        try:
            _run_cache.save(result.run_id, out_payload)
        except Exception:
            log.exception("run cache save failed")
        try:
            com = out_payload.get("commentary") or {}
            stats = com.get("stats") or {}
            _cost_log.append(
                company_name=result.result.company_name,
                period_label=result.result.current_period_label,
                employer_cost_delta=result.result.employer_cost_delta,
                headcount_delta=result.result.headcount_delta,
                cost_usd=float(stats.get("cost_usd") or 0),
                model=stats.get("model") or "",
                elapsed_ms=result.elapsed_ms,
                skipped_ai=skip_ai,
            )
        except Exception:
            log.exception("cost log append failed")
        return jsonify(out_payload)
    finally:
        try: _analyse_lock.release()
        except RuntimeError: pass


@app.route("/api/export", methods=["POST"])
def api_export():
    if not _csrf_check():
        return jsonify(error="CSRF token missing or invalid."), 403
    rid = (request.form.get("run_id") or "").strip()
    if not _safe_run_id(rid):
        return jsonify(error="Invalid run id."), 400
    payload = _run_cache.get(rid)
    if payload is None:
        return jsonify(error="Run not cached."), 404

    from payroll_ai import CallStats, PayrollNarrative
    from payroll_engine import DepartmentRollup, PayrollResult, Variance
    from payroll_schema import Employee, PayrollInput
    from pipeline import AnalysisResult

    inp_d = payload.get("inputs") or {}
    res_d = payload.get("result") or {}
    com_d = payload.get("commentary")

    def _mk_employees(items):
        return [Employee(**{k: e.get(k, "") if k in {"employee_id", "name", "department", "role"}
                              else (e.get(k, 0) or 0)
                              for k in Employee.__dataclass_fields__})
                for e in items]

    inp_obj = PayrollInput(
        company_name=inp_d.get("company_name", ""),
        prior_period_label=inp_d.get("prior_period_label", ""),
        current_period_label=inp_d.get("current_period_label", ""),
        base_currency=inp_d.get("base_currency", "GBP"),
        prior_run=_mk_employees(inp_d.get("prior_run") or []),
        current_run=_mk_employees(inp_d.get("current_run") or []),
        notes=inp_d.get("notes", ""),
    )

    variances = [Variance(**{k: v.get(k, "") if k in {"kind", "employee_id", "employee_name", "department", "detail"}
                                else (v.get(k, 0) or 0)
                                for k in Variance.__dataclass_fields__})
                  for v in (res_d.get("variances") or [])]
    dept_rollups = [DepartmentRollup(**{k: (d.get(k, 0) or 0) if k != "department"
                                          else d.get(k, "")
                                          for k in DepartmentRollup.__dataclass_fields__})
                    for d in (res_d.get("department_rollups") or [])]

    res_obj = PayrollResult(
        company_name=res_d.get("company_name", ""),
        prior_period_label=res_d.get("prior_period_label", ""),
        current_period_label=res_d.get("current_period_label", ""),
        base_currency=res_d.get("base_currency", "GBP"),
        prior_headcount=res_d.get("prior_headcount", 0),
        current_headcount=res_d.get("current_headcount", 0),
        prior_gross_total=res_d.get("prior_gross_total", 0),
        current_gross_total=res_d.get("current_gross_total", 0),
        prior_employer_cost_total=res_d.get("prior_employer_cost_total", 0),
        current_employer_cost_total=res_d.get("current_employer_cost_total", 0),
        variances=variances,
        variance_counts=dict(res_d.get("variance_counts") or {}),
        variance_impact=dict(res_d.get("variance_impact") or {}),
        department_rollups=dept_rollups,
    )

    com_obj = None
    if com_d:
        com_obj = PayrollNarrative(
            headline=com_d.get("headline", ""),
            summary=com_d.get("summary", ""),
            drivers=dict(com_d.get("drivers") or {}),
            actions=list(com_d.get("actions") or []),
            warnings=list(com_d.get("warnings") or []),
            provider=com_d.get("provider", "fallback"),
            stats=CallStats(**{k: v for k, v in (com_d.get("stats") or {}).items()
                                if k in CallStats.__dataclass_fields__}),
        )
    analysis_obj = AnalysisResult(
        run_id=rid, inputs=inp_obj, result=res_obj, commentary=com_obj,
        elapsed_ms=payload.get("elapsed_ms", 0),
        warnings=payload.get("warnings") or [],
    )

    chart_paths = {}
    for name in ("bridge", "department", "kinds"):
        p = CHART_OUTPUTS / rid / f"{name}.png"
        if p.is_file():
            chart_paths[name] = p

    try:
        xlsx = write_workbook(analysis_obj, OUTPUTS, charts=chart_paths)
        var_csv = write_variances_csv(res_obj, OUTPUTS / f"variances_{rid}.csv")
        dept_csv = write_departments_csv(res_obj, OUTPUTS / f"departments_{rid}.csv")
        nar_csv = None
        if com_obj:
            nar_csv = write_narrative_csv(com_obj, OUTPUTS / f"narrative_{rid}.csv")
    except Exception as e:
        log.exception("export failed")
        return jsonify(error=f"Export failed: {_scrub_error(e)}"), 500
    return jsonify(
        xlsx=xlsx.name, variances_csv=var_csv.name,
        departments_csv=dept_csv.name,
        narrative_csv=nar_csv.name if nar_csv else None,
    )


@app.route("/api/charts/<run_id>/<name>")
def api_chart(run_id: str, name: str):
    if not _safe_run_id(run_id):
        abort(400)
    if name not in {"bridge.png", "department.png", "kinds.png"}:
        abort(400)
    safe = safe_join(str(CHART_OUTPUTS), run_id, name)
    if not safe or not Path(safe).is_file():
        abort(404)
    return send_file(safe, mimetype="image/png")


@app.route("/api/download/<filename>")
def api_download(filename: str):
    safe = safe_join(str(OUTPUTS), secure_filename(filename))
    if not safe or not Path(safe).is_file():
        abort(404)
    return send_file(safe, as_attachment=True)


@app.errorhandler(413)
def too_large(_e):
    return jsonify(error=f"Request exceeds {MAX_REQUEST_BYTES // 1024} KB cap."), 413


@app.route("/favicon.ico")
def favicon():
    p = HERE / "static" / "favicon.svg"
    if p.is_file():
        return send_file(p)
    return ("", 204)


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=int(os.getenv("DAY27_PORT", "1027")))
    p.add_argument("--debug", action="store_true")
    args = p.parse_args(argv)
    log.info("Day 27 Payroll on http://%s:%s", args.host, args.port)
    app.run(host=args.host, port=args.port, debug=args.debug, use_reloader=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
