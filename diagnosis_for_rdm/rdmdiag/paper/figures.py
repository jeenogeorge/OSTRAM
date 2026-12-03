"""Publication figures. Captions live in the paper, not in the image.

Colours and markers come from the Futures sheet. The default colours are a
validated colour-blind-safe set; every figure also separates futures by marker
shape or position, so colour never carries identity alone.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

from .inputs import Inputs  # noqa: E402
from .prim import Box  # noqa: E402

INK, SUB, GRID = "#2b2b2b", "#6b6b6b", "#e6e6e6"
OK_GREY, VULN = "#c9c9c9", "#f47230"


def _style():
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 10,
        "axes.edgecolor": "#9a9a9a", "axes.labelcolor": INK,
        "xtick.color": SUB, "ytick.color": SUB,
        "axes.spines.top": False, "axes.spines.right": False,
    })


def _save(fig, out_dir: Path, name: str, formats: list[str], dpi: int) -> list[Path]:
    paths = []
    for fmt in formats:
        p = out_dir / f"{name}.{fmt}"
        fig.savefig(p, dpi=dpi, bbox_inches="tight")
        paths.append(p)
    plt.close(fig)
    return paths


def spread(fm: pd.DataFrame, inp: Inputs, budget: float, out_dir, name, formats, dpi, seed=1):
    """Figure 2: box + dots of cost and emissions for every named future (sampled futures only)."""

    _style()
    rng = np.random.default_rng(seed)
    specs = inp.included
    data = fm[fm.Sample > 0]
    fig, axes = plt.subplots(1, 2, figsize=(10, 1.2 + 0.85 * len(specs)), sharey=True)
    units = (inp.metrics["Cost"].unit, inp.metrics["Emissions"].unit)
    for k, (col, xl) in enumerate([("Cost", f"Total discounted system cost ({units[0]})"),
                                   ("Emissions", f"Cumulative CO₂ emissions ({units[1]})")]):
        a = axes[k]
        vals = [data.loc[data.Named_Future == s.future_id, col].dropna().values for s in specs]
        bp = a.boxplot(vals, orientation="horizontal", widths=0.5, patch_artist=True, showfliers=False,
                       whis=(5, 95), medianprops=dict(color=INK, lw=2),
                       whiskerprops=dict(color=SUB), capprops=dict(color=SUB))
        for i, b in enumerate(bp["boxes"]):
            b.set(facecolor=specs[i].colour + "55", edgecolor=specs[i].colour, lw=1.5)
        for i, v in enumerate(vals):
            a.scatter(v, np.full(len(v), i + 1) + rng.uniform(-0.18, 0.18, len(v)), s=9,
                      color=specs[i].colour, alpha=0.6, lw=0, zorder=3)
        a.set_xlabel(xl)
        a.grid(axis="x", color=GRID)
        a.set_axisbelow(True)
        if col == "Emissions":
            a.axvline(budget, color=INK, ls="--", lw=1)
            a.text(budget, 1.0, " Emissions budget", fontsize=8, color=INK, va="bottom",
                   transform=a.get_xaxis_transform())
    # Axes share y, and boxplot resets tick labels: set labels and order once, after both panels.
    axes[0].set_yticks(range(1, len(specs) + 1))
    axes[0].set_yticklabels([s.label for s in specs])
    axes[0].set_ylim(len(specs) + 0.5, 0.5)
    fig.tight_layout()
    return _save(fig, out_dir, name, formats, dpi)


def tradeoff(fm: pd.DataFrame, inp: Inputs, budget: float, out_dir, name, formats, dpi):
    """Figure 3: cost against emissions, one point per future."""

    _style()
    fig, a = plt.subplots(figsize=(7.2, 5))
    for s in inp.included:
        g = fm[(fm.Named_Future == s.future_id) & (fm.Sample > 0)]
        a.scatter(g.Cost, g.Emissions, s=22, marker=s.marker, color=s.colour, alpha=0.75,
                  edgecolor="white", lw=0.6, label=s.label)
        c = fm[(fm.Named_Future == s.future_id) & (fm.Sample == 0)]
        if len(c):
            a.scatter(c.Cost, c.Emissions, s=90, marker=s.marker, facecolor="none", edgecolor=INK, lw=1.4)
    a.axhline(budget, color=INK, ls="--", lw=1)
    a.annotate("Emissions budget", (0.01, budget), xycoords=("axes fraction", "data"),
               xytext=(0, 4), textcoords="offset points", fontsize=8, color=INK)
    a.scatter([], [], s=90, marker="o", facecolor="none", edgecolor=INK, lw=1.4, label="Central future")
    a.set_xlabel(f"Total discounted system cost ({inp.metrics['Cost'].unit})")
    a.set_ylabel(f"Cumulative CO₂ emissions ({inp.metrics['Emissions'].unit})")
    a.grid(color=GRID)
    a.set_axisbelow(True)
    a.legend(frameon=False, loc="best", fontsize=8.5)
    fig.tight_layout()
    return _save(fig, out_dir, name, formats, dpi)


def discovery(X: pd.DataFrame, vulnerable: np.ndarray, box: Box, x_col: str, y_col: str,
              labels: dict, criterion: str, out_dir, name, formats, dpi):
    """Figure 4: futures of one strategy on two uncertainties, vulnerable highlighted, PRIM box drawn."""

    _style()
    fig, a = plt.subplots(figsize=(7.2, 5))
    v = np.asarray(vulnerable, bool)
    a.scatter(X.loc[~v, x_col], X.loc[~v, y_col], s=26, color=OK_GREY, edgecolor="white", lw=0.6,
              label="Acceptable")
    a.scatter(X.loc[v, x_col], X.loc[v, y_col], s=30, marker="^", color=VULN, edgecolor="white", lw=0.6,
              label=f"Vulnerable ({criterion.lower()} criterion)")
    x0, x1 = box.lower[x_col], box.upper[x_col]
    y0, y1 = box.lower[y_col], box.upper[y_col]
    a.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False, ec=INK, lw=1.5))
    others = [c for c in box.restricted if c not in (x_col, y_col)]
    note = f"PRIM box: coverage {box.coverage:.0%}, density {box.density:.0%}"
    if others:
        note += f"\nalso restricts {', '.join(others)} (not shown)"
    pad = 0.06 * (X[y_col].max() - X[y_col].min())
    a.set_ylim(X[y_col].min() - pad, X[y_col].max() + 2.5 * pad)
    a.text(x0, y1 + 0.3 * pad, note, fontsize=8.5, color=INK, va="bottom")
    a.set_xlabel(f"{x_col} {labels.get(x_col, '')}".strip())
    a.set_ylabel(f"{y_col} {labels.get(y_col, '')}".strip())
    a.grid(color=GRID)
    a.set_axisbelow(True)
    a.legend(frameon=False, loc="lower left", fontsize=8.5)
    fig.tight_layout()
    return _save(fig, out_dir, name, formats, dpi)


def interconnector(outputs: pd.DataFrame, inp: Inputs, tech: str, variable: str, out_dir, name, formats, dpi):
    """Figure S1: interconnector capacity by named future, median and 10th-90th percentile band."""

    if variable not in outputs or "TECHNOLOGY" not in outputs:
        return []
    sub = outputs[(outputs.TECHNOLOGY == tech) & outputs[variable].notna()]
    if sub.empty:
        return []
    _style()
    fig, a = plt.subplots(figsize=(7.2, 4.2))
    for i, s in enumerate(inp.included):
        g = sub[(sub.Named_Future == s.future_id) & (sub.Sample > 0)]
        if g.empty:
            g = sub[sub.Named_Future == s.future_id]
        if g.empty:
            continue
        piv = g.pivot_table(index="YEAR", columns="Future_ID", values=variable, aggfunc="sum")
        q = piv.quantile([0.1, 0.5, 0.9], axis=1).T
        a.fill_between(q.index, q[0.1], q[0.9], color=s.colour, alpha=0.15, lw=0)
        a.plot(q.index, q[0.5], color=s.colour, lw=2, ls=["-", "--", "-.", ":"][i % 4], label=s.label)
    a.set_ylabel(f"{tech} capacity (GW)")
    a.grid(color=GRID)
    a.set_axisbelow(True)
    a.legend(frameon=False, fontsize=8.5, loc="upper left")
    fig.tight_layout()
    return _save(fig, out_dir, name, formats, dpi)


def drivers(X: pd.DataFrame, target: pd.Series, labels: dict, xlabel: str, out_dir, name, formats, dpi):
    """Figure S2: absolute Spearman rank correlation of each uncertainty with a result."""

    _style()
    ranks = X.rank()
    t = target.rank()
    score = ranks.apply(lambda c: abs(np.corrcoef(c, t)[0, 1]) if c.std() > 0 else 0.0).sort_values()
    fig, a = plt.subplots(figsize=(7.2, 0.9 + 0.42 * len(score)))
    names = [f"{c} {labels.get(c, '')}".strip() for c in score.index]
    a.barh(names, score.values, color="#257de0", height=0.6)
    for yv, v in enumerate(score.values):
        a.text(v + 0.01, yv, f"{v:.2f}", va="center", fontsize=8.5, color=INK)
    a.set_xlabel(xlabel)
    a.set_xlim(0, max(1.0, score.max() + 0.1))
    a.grid(axis="x", color=GRID)
    a.set_axisbelow(True)
    fig.tight_layout()
    return _save(fig, out_dir, name, formats, dpi), score.sort_values(ascending=False)
