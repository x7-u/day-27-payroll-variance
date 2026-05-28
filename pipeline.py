"""Day 27. Payroll variance orchestrator."""
from __future__ import annotations

import hashlib
import json
import logging
import time
from dataclasses import dataclass, field

from payroll_ai import PayrollNarrative, narrative as draft_narrative
from payroll_engine import PayrollResult, compute
from payroll_schema import PayrollInput, parse_inputs

log = logging.getLogger(__name__)


@dataclass
class AnalysisResult:
    run_id: str
    inputs: PayrollInput
    result: PayrollResult
    commentary: PayrollNarrative | None = None
    elapsed_ms: int = 0
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "run_id": self.run_id,
            "inputs": self.inputs.to_dict(),
            "result": self.result.to_dict(),
            "commentary": self.commentary.to_dict() if self.commentary else None,
            "elapsed_ms": self.elapsed_ms,
            "warnings": self.warnings,
        }


def _deterministic_run_id(inp: PayrollInput) -> str:
    d = inp.to_dict(); d.pop("notes", None)
    blob = json.dumps(d, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()[:12]


def analyse(raw, *, skip_ai: bool = False,
            api_key: str | None = None, model: str | None = None,
            run_id: str | None = None) -> AnalysisResult:
    t0 = time.monotonic()
    inp = raw if isinstance(raw, PayrollInput) else parse_inputs(raw)
    rid = run_id or _deterministic_run_id(inp)

    res = compute(inp)

    if skip_ai:
        from payroll_ai import fallback_narrative
        nar = fallback_narrative(res)
    else:
        nar = draft_narrative(res, api_key=api_key, model=model)

    elapsed = int((time.monotonic() - t0) * 1000)
    warnings: list[str] = []
    if nar and nar.warnings:
        warnings.extend(nar.warnings)
    return AnalysisResult(
        run_id=rid, inputs=inp, result=res,
        commentary=nar, elapsed_ms=elapsed, warnings=warnings,
    )
