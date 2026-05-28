"""Day 27 payroll pipeline tests."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from pipeline import analyse


HERE = Path(__file__).resolve().parent
SAMPLES_DIR = HERE.parent / "sample_data"


def _good() -> dict:
    return {
        "company_name": "Test Ltd",
        "prior_period_label": "2026-03",
        "current_period_label": "2026-04",
        "base_currency": "GBP",
        "prior_run": [
            {"employee_id": "E1", "name": "Alice", "department": "Eng",
             "gross_pay": 5000, "employer_ni": 600, "employer_pension": 150,
             "income_tax": 900, "employee_ni": 350, "net_pay": 3750},
        ],
        "current_run": [
            {"employee_id": "E1", "name": "Alice", "department": "Eng",
             "gross_pay": 5100, "employer_ni": 612, "employer_pension": 153,
             "income_tax": 920, "employee_ni": 360, "net_pay": 3820},
        ],
    }


def test_analyse_returns_result():
    a = analyse(_good(), skip_ai=True)
    assert a.result is not None
    assert a.commentary is not None
    assert a.commentary.headline


def test_run_id_deterministic():
    a1 = analyse(_good(), skip_ai=True)
    a2 = analyse(_good(), skip_ai=True)
    assert a1.run_id == a2.run_id


def test_run_id_changes_with_inputs():
    a1 = analyse(_good(), skip_ai=True)
    p = _good()
    p["current_run"][0]["gross_pay"] = 5500
    a2 = analyse(p, skip_ai=True)
    assert a1.run_id != a2.run_id


def test_notes_dont_affect_run_id():
    p1 = _good(); p1["notes"] = "a"
    p2 = _good(); p2["notes"] = "b"
    assert analyse(p1, skip_ai=True).run_id == analyse(p2, skip_ai=True).run_id


def test_skip_ai_uses_fallback():
    a = analyse(_good(), skip_ai=True)
    assert a.commentary.provider == "fallback"


def test_to_dict_json_serialisable():
    a = analyse(_good(), skip_ai=True)
    blob = json.dumps(a.to_dict())
    assert "variances" in blob


@pytest.mark.parametrize("sample", ["growth", "restructure", "seasonal", "stable"])
def test_bundled_samples_run(sample):
    p = SAMPLES_DIR / f"sample_{sample}.json"
    if not p.is_file():
        pytest.skip(f"sample {sample} not on disk")
    payload = json.loads(p.read_text(encoding="utf-8"))
    a = analyse(payload, skip_ai=True)
    assert a.result.prior_headcount > 0
    assert a.result.current_headcount > 0


def test_growth_sample_has_starters():
    p = SAMPLES_DIR / "sample_growth.json"
    if not p.is_file():
        pytest.skip("growth sample not on disk")
    payload = json.loads(p.read_text(encoding="utf-8"))
    a = analyse(payload, skip_ai=True)
    starter_count = a.result.variance_counts.get("new_starter", 0)
    assert starter_count >= 1


def test_restructure_sample_has_leavers():
    p = SAMPLES_DIR / "sample_restructure.json"
    if not p.is_file():
        pytest.skip("restructure sample not on disk")
    payload = json.loads(p.read_text(encoding="utf-8"))
    a = analyse(payload, skip_ai=True)
    leaver_count = a.result.variance_counts.get("leaver", 0)
    assert leaver_count >= 2


def test_seasonal_sample_has_overtime():
    p = SAMPLES_DIR / "sample_seasonal.json"
    if not p.is_file():
        pytest.skip("seasonal sample not on disk")
    payload = json.loads(p.read_text(encoding="utf-8"))
    a = analyse(payload, skip_ai=True)
    ot_count = a.result.variance_counts.get("overtime", 0)
    assert ot_count >= 4
