"""Day 27. Payroll variance charts."""
from __future__ import annotations

import logging
from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402

log = logging.getLogger(__name__)

# HR / payroll palette - clean blue-grey corporate
INK = "#1B2735"
PAPER = "#FFFFFF"
PAPER_SOFT = "#F4F6F8"
BLUE = "#3B6EA8"
TEAL = "#2A7B7A"
GOLD = "#C28A1F"
RED = "#B94343"
GREEN = "#3F8F58"
GREY_LIGHT = "#C8D0D8"


def _style():
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Inter", "Helvetica Neue", "Arial", "DejaVu Sans"],
        "axes.edgecolor": INK, "axes.labelcolor": INK,
        "xtick.color": INK, "ytick.color": INK,
        "axes.titleweight": "bold", "axes.titlecolor": INK,
        "figure.facecolor": PAPER, "axes.facecolor": PAPER,
    })


def render_variance_bridge(result, out_path: Path) -> Path:
    """Waterfall bridging prior to current employer cost."""
    _style()
    starter = result.variance_impact.get("new_starter", 0)
    leaver = result.variance_impact.get("leaver", 0)
    salary = result.variance_impact.get("salary_change", 0)
    overtime = result.variance_impact.get("overtime", 0)
    bonus = result.variance_impact.get("bonus", 0)
    nic = result.variance_impact.get("nic_threshold", 0)
    pension = result.variance_impact.get("pension_change", 0)

    labels = ["Prior", "Starters", "Leavers", "Salary",
               "Overtime", "Bonus", "Pension", "NIC", "Current"]
    values = [result.prior_employer_cost_total,
              starter, leaver, salary,
              overtime, bonus, pension, nic,
              result.current_employer_cost_total]

    # Cumulative starting positions for bridge bars
    bottoms = [0]
    running = result.prior_employer_cost_total
    for v in values[1:-1]:
        bottoms.append(running if v >= 0 else running + v)
        running += v
    bottoms.append(0)

    heights = [values[0]] + [abs(v) for v in values[1:-1]] + [values[-1]]
    colors = [INK]
    for v in values[1:-1]:
        if v > 0: colors.append(RED)
        elif v < 0: colors.append(GREEN)
        else: colors.append(GREY_LIGHT)
    colors.append(BLUE)

    fig, ax = plt.subplots(figsize=(10, 4.8))
    ax.bar(labels, heights, bottom=bottoms, color=colors,
            edgecolor=INK, linewidth=0.8)
    ax.set_title(f"EMPLOYER COST BRIDGE  /  "
                  f"{result.prior_period_label or 'prior'} to "
                  f"{result.current_period_label or 'current'}", fontsize=13)
    ax.set_ylabel(f"{result.base_currency}")
    ax.tick_params(axis="x", rotation=20)
    for i, (l, v) in enumerate(zip(labels, values)):
        h = heights[i] + bottoms[i] if i not in {0, len(labels) - 1} else heights[i]
        ax.text(i, h * 1.005, f"{v:+,.0f}" if i not in {0, len(labels) - 1}
                 else f"{v:,.0f}",
                 ha="center", fontsize=9, color=INK)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    plt.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=150, facecolor=PAPER)
    plt.close(fig)
    return out_path


def render_department(result, out_path: Path) -> Path:
    _style()
    depts = result.department_rollups[:10]
    if not depts:
        depts = []
    labels = [d.department for d in depts]
    prior = [d.prior_employer_cost / 1000 for d in depts]
    cur = [d.current_employer_cost / 1000 for d in depts]

    fig, ax = plt.subplots(figsize=(9, 4.8))
    x = list(range(len(labels)))
    w = 0.4
    ax.bar([i - w/2 for i in x], prior, w, label="Prior",
            color=GREY_LIGHT, edgecolor=INK)
    ax.bar([i + w/2 for i in x], cur, w, label="Current",
            color=BLUE, edgecolor=INK)
    ax.set_xticks(x); ax.set_xticklabels(labels, rotation=20)
    ax.set_ylabel(f"{result.base_currency} (thousands)")
    ax.set_title("EMPLOYER COST BY DEPARTMENT", fontsize=14)
    ax.legend(frameon=False)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    plt.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=150, facecolor=PAPER)
    plt.close(fig)
    return out_path


def render_variance_kinds(result, out_path: Path) -> Path:
    _style()
    items = [(k, v) for k, v in result.variance_counts.items() if v > 0]
    if not items:
        items = [("none", 0)]
    items.sort(key=lambda x: x[1], reverse=True)
    labels = [k.replace("_", " ").title() for k, _ in items]
    counts = [v for _, v in items]

    fig, ax = plt.subplots(figsize=(7.5, 4.8))
    bars = ax.barh(labels, counts, color=TEAL, edgecolor=INK, linewidth=1.0)
    for bar, c in zip(bars, counts):
        ax.text(bar.get_width() + 0.2, bar.get_y() + bar.get_height() / 2,
                 str(c), va="center", fontsize=10, color=INK)
    ax.set_xlabel("Variances")
    ax.set_title("VARIANCES BY KIND", fontsize=14)
    ax.invert_yaxis()
    ax.set_xlim(0, max(counts + [10]) * 1.18)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    plt.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=150, facecolor=PAPER)
    plt.close(fig)
    return out_path


def render_all(result, out_dir: Path) -> dict[str, Path]:
    out: dict[str, Path] = {}
    try: out["bridge"] = render_variance_bridge(result, out_dir / "bridge.png")
    except Exception as e: log.warning("bridge chart failed: %s", e)
    try: out["department"] = render_department(result, out_dir / "department.png")
    except Exception as e: log.warning("department chart failed: %s", e)
    try: out["kinds"] = render_variance_kinds(result, out_dir / "kinds.png")
    except Exception as e: log.warning("kinds chart failed: %s", e)
    return out
