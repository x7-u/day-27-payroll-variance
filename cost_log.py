"""Day 27. Persistent cost log."""
from __future__ import annotations

import datetime as dt
import json
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path

DEFAULT_LOG_PATH = Path(__file__).resolve().parent / "outputs" / "runs.jsonl"


@dataclass
class CostSummary:
    runs: int
    cost_usd_total: float
    last_run_at: str | None


class CostLog:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path is not None else DEFAULT_LOG_PATH
        self._lock = threading.Lock()

    def append(self, *, company_name: str, period_label: str,
               employer_cost_delta: float, headcount_delta: int,
               cost_usd: float, model: str,
               elapsed_ms: int, skipped_ai: bool) -> dict:
        entry = {
            "id": uuid.uuid4().hex[:12],
            "ts": dt.datetime.now(dt.UTC).replace(microsecond=0, tzinfo=None).isoformat() + "Z",
            "company_name": company_name, "period_label": period_label,
            "employer_cost_delta": round(float(employer_cost_delta or 0), 2),
            "headcount_delta": int(headcount_delta or 0),
            "cost_usd": round(float(cost_usd or 0), 6),
            "model": model or "",
            "elapsed_ms": int(elapsed_ms or 0),
            "skipped_ai": bool(skipped_ai),
        }
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry
