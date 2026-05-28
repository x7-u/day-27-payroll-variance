"""Day 27. Payroll variance narrative AI."""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field

log = logging.getLogger(__name__)


SYSTEM_PROMPT = """You are a payroll manager writing the narrative that
goes alongside the monthly payroll variance reconciliation. Plain
English. Cite specific GBP figures. Group variances into the headline
drivers a finance director would care about.

Return STRICT JSON. Shape:

{
  "headline": "one sentence on the overall employer-cost movement",
  "summary": "two to three sentences on the period story",
  "drivers": {
    "starters_leavers": "one or two sentences",
    "salary_changes": "one or two sentences",
    "overtime_and_bonus": "one or two sentences",
    "nic_and_pension": "one or two sentences"
  },
  "actions": ["string", "string", "string"],
  "warnings": ["string"]
}

Conventions:
- Headlines first, narrative tight.
- Quote specific GBP movements (e.g. 'employer cost rose GBP 12,400 vs
  prior period').
- No em or en dashes.
- Plain professional voice, not corporate marketing.
"""


@dataclass
class CallStats:
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    model: str = ""
    cache_hit_tokens: int = 0
    latency_ms: int = 0


@dataclass
class PayrollNarrative:
    headline: str = ""
    summary: str = ""
    drivers: dict[str, str] = field(default_factory=dict)
    actions: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    stats: CallStats = field(default_factory=CallStats)
    provider: str = "fallback"

    def to_dict(self) -> dict:
        return {
            "headline": self.headline, "summary": self.summary,
            "drivers": self.drivers, "actions": self.actions,
            "warnings": self.warnings, "provider": self.provider,
            "stats": {
                "input_tokens": self.stats.input_tokens,
                "output_tokens": self.stats.output_tokens,
                "cost_usd": self.stats.cost_usd,
                "model": self.stats.model,
                "cache_hit_tokens": self.stats.cache_hit_tokens,
                "latency_ms": self.stats.latency_ms,
            },
        }


def _digest(r) -> str:
    lines = [
        f"Company: {r.company_name}",
        f"Prior period: {r.prior_period_label}",
        f"Current period: {r.current_period_label}",
        f"Currency: {r.base_currency}",
        "",
        f"Headcount: {r.prior_headcount} -> {r.current_headcount} (delta {r.headcount_delta:+d})",
        f"Gross pay total: {r.prior_gross_total:,.0f} -> {r.current_gross_total:,.0f} (delta {r.gross_delta:+,.0f})",
        f"Employer cost total: {r.prior_employer_cost_total:,.0f} -> {r.current_employer_cost_total:,.0f} (delta {r.employer_cost_delta:+,.0f})",
        f"Employer cost delta %: {r.employer_cost_delta_pct*100:+.1f}%"
        if r.employer_cost_delta_pct is not None else "Employer cost delta %: n/a",
        "",
        "VARIANCE BREAKDOWN (count / employer-cost impact):",
    ]
    for kind, count in r.variance_counts.items():
        if count:
            impact = r.variance_impact.get(kind, 0)
            lines.append(f"  {kind}: {count} / {impact:+,.0f}")

    lines.append("")
    lines.append("TOP 10 VARIANCES BY ABSOLUTE EMPLOYER-COST IMPACT:")
    lines.append("kind|employee|department|impact_employer|detail")
    sorted_v = sorted(r.variances,
                       key=lambda v: abs(v.impact_employer_cost), reverse=True)[:10]
    for v in sorted_v:
        lines.append(f"{v.kind}|{v.employee_name or v.employee_id}|"
                      f"{v.department}|{v.impact_employer_cost:+,.0f}|{v.detail}")

    lines.append("")
    lines.append("DEPARTMENT ROLLUP:")
    lines.append("department|hc_prior|hc_current|cost_prior|cost_current|cost_delta")
    for d in r.department_rollups:
        lines.append(f"{d.department}|{d.prior_headcount}|{d.current_headcount}|"
                      f"{d.prior_employer_cost:,.0f}|{d.current_employer_cost:,.0f}|"
                      f"{d.cost_delta:+,.0f}")
    return "\n".join(lines)


def fallback_narrative(r) -> PayrollNarrative:
    direction = "rose" if r.employer_cost_delta > 0 else ("fell"
        if r.employer_cost_delta < 0 else "held flat")
    pct = (f" ({r.employer_cost_delta_pct*100:+.1f}%)"
            if r.employer_cost_delta_pct is not None else "")
    headline = (
        f"Employer cost {direction} {r.base_currency} {abs(r.employer_cost_delta):,.0f}"
        f"{pct} between {r.prior_period_label or 'prior period'} and "
        f"{r.current_period_label or 'current period'}."
    )
    starter_count = r.variance_counts.get("new_starter", 0)
    leaver_count = r.variance_counts.get("leaver", 0)
    starter_cost = r.variance_impact.get("new_starter", 0)
    leaver_cost = r.variance_impact.get("leaver", 0)
    salary_change_cost = r.variance_impact.get("salary_change", 0)
    ot_cost = r.variance_impact.get("overtime", 0)
    bonus_cost = r.variance_impact.get("bonus", 0)
    nic_cost = r.variance_impact.get("nic_threshold", 0)
    pension_cost = r.variance_impact.get("pension_change", 0)

    summary = (
        f"Headcount moved from {r.prior_headcount} to {r.current_headcount} "
        f"({r.headcount_delta:+d}). The biggest contributors to the "
        f"{r.base_currency} {r.employer_cost_delta:+,.0f} employer-cost "
        f"movement were "
        + (f"{starter_count} new starters (adding "
            f"{r.base_currency} {starter_cost:,.0f}) " if starter_count else "")
        + (f"and {leaver_count} leavers (saving "
            f"{r.base_currency} {abs(leaver_cost):,.0f}) " if leaver_count else "")
        + "during the period."
    )
    drivers = {
        "starters_leavers": (
            f"{starter_count} starters added "
            f"{r.base_currency} {starter_cost:,.0f}; "
            f"{leaver_count} leavers saved "
            f"{r.base_currency} {abs(leaver_cost):,.0f}." if (starter_count or leaver_count) else
            "No headcount movements this period."
        ),
        "salary_changes": (
            f"Salary changes affected "
            f"{r.variance_counts.get('salary_change', 0)} employees and "
            f"contributed {r.base_currency} {salary_change_cost:+,.0f} to "
            "employer cost." if r.variance_counts.get("salary_change", 0) else
            "No material salary changes this period."
        ),
        "overtime_and_bonus": (
            f"Overtime moved {r.base_currency} {ot_cost:+,.0f}; "
            f"bonus moved {r.base_currency} {bonus_cost:+,.0f}."
            if (ot_cost or bonus_cost) else
            "Overtime and bonus held flat this period."
        ),
        "nic_and_pension": (
            f"NIC threshold effects contributed "
            f"{r.base_currency} {nic_cost:+,.0f}; pension changes "
            f"contributed {r.base_currency} {pension_cost:+,.0f}."
            if (nic_cost or pension_cost) else
            "NIC and pension contributions held in line with the gross pay pattern."
        ),
    }
    actions = [
        "Review starter / leaver list with HR to confirm the period count is correct.",
        "Validate the NIC threshold-crossing employees against the HMRC monthly NI bands.",
        "Spot-check the top three salary-change employees against signed contract amendments.",
    ]
    return PayrollNarrative(
        headline=headline, summary=summary, drivers=drivers,
        actions=actions,
        warnings=["Deterministic fallback. No DEEPSEEK_API_KEY set; "
                   "live AI would tailor the prose to the specific period."],
        provider="fallback",
    )


def narrative(result, *, api_key: str | None = None,
               model: str | None = None,
               timeout: float = 30.0) -> PayrollNarrative:
    key = api_key or os.getenv("DEEPSEEK_API_KEY", "")
    if not key:
        return fallback_narrative(result)
    try:
        import sys
        from pathlib import Path
        root = Path(__file__).resolve().parent
        if str(root) not in sys.path:
            sys.path.insert(0, str(root))
        from shared.deepseek_client import ask_deepseek_json_with_stats
    except ImportError as e:
        log.warning("deepseek client unavailable: %s", e)
        out = fallback_narrative(result)
        out.warnings.insert(0, f"deepseek client import failed: {e}")
        return out

    user_prompt = (
        f"Payroll variance digest:\n\n{_digest(result)}\n\n"
        "Write the narrative per the system instructions."
    )
    try:
        data, stats = ask_deepseek_json_with_stats(
            user_prompt, system=SYSTEM_PROMPT, max_tokens=1200,
            model=model, api_key=key, timeout=timeout,
        )
    except Exception as e:  # noqa: BLE001
        log.warning("DeepSeek call failed: %s", e)
        out = fallback_narrative(result)
        out.warnings.insert(0, f"AI call failed: {e}")
        return out

    call_stats = CallStats(
        input_tokens=getattr(stats, "input_tokens", 0),
        output_tokens=getattr(stats, "output_tokens", 0),
        cost_usd=getattr(stats, "cost_usd", 0.0),
        model=getattr(stats, "model", model or ""),
        cache_hit_tokens=getattr(stats, "cache_hit_tokens", 0),
        latency_ms=getattr(stats, "latency_ms", 0),
    )
    return PayrollNarrative(
        headline=str(data.get("headline") or "").strip(),
        summary=str(data.get("summary") or "").strip(),
        drivers=dict(data.get("drivers") or {}),
        actions=list(data.get("actions") or []),
        warnings=list(data.get("warnings") or []),
        stats=call_stats, provider="deepseek",
    )
