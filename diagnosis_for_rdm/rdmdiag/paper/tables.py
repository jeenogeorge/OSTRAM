"""The paper's tables, as DataFrames ready for CSV and Excel."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .inputs import Inputs
from .metrics import add_regret, evaluated
from .prim import Box


def _rng(v: pd.Series, d: int = 0) -> str:
    v = v.dropna()
    if v.empty:
        return ""
    p10, p50, p90 = np.percentile(v, [10, 50, 90])
    return f"{p50:,.{d}f} ({p10:,.{d}f}–{p90:,.{d}f})"


def robustness_summary(fm: pd.DataFrame, inp: Inputs, digits: dict) -> pd.DataFrame:
    """Table 3: one row per named future (sampled futures only)."""

    cu, eu = inp.metrics["Cost"].unit, inp.metrics["Emissions"].unit
    rows = []
    for s in inp.included:
        g = evaluated(fm, s.future_id)
        c = fm[(fm.Named_Future == s.future_id) & (fm.Sample == 0)]
        row = {
            "Named future": s.label, "Role": s.role, "Sampled futures evaluated": len(g),
            f"Cost, median (p10–p90), {cu}": _rng(g.Cost, digits["cost"]),
            f"Emissions, median (p10–p90), {eu}": _rng(g.Emissions, digits["emissions"]),
            f"Central future cost, {cu}": round(float(c.Cost.iloc[0]), digits["cost"]) if len(c) else "",
            f"Central future emissions, {eu}": round(float(c.Emissions.iloc[0]), digits["emissions"]) if len(c) else "",
        }
        if s.role == "Strategy":
            row["Median cost regret (%)"] = round(float(g.Cost_Regret_pct.median()), 1)
            row["Max cost regret (%)"] = round(float(g.Cost_Regret_pct.max()), 1)
            row["Futures acceptable (%)"] = int(round(100 * float(g.Acceptable.mean())))
        else:
            row["Median cost regret (%)"] = "–"
            row["Max cost regret (%)"] = "–"
            row["Futures acceptable (%)"] = f"{int(round(100 * float((~g.Fails_Emissions).mean())))} (emissions test only)"
        rows.append(row)
    return pd.DataFrame(rows)


def deltas_summary(deltas: pd.DataFrame, inp: Inputs, reference: str, digits: dict) -> pd.DataFrame:
    """Cost of each named future relative to the reference, paired by sample."""

    if deltas.empty:
        return pd.DataFrame()
    lab = {f.future_id: f.label for f in inp.futures}
    cu, eu = inp.metrics["Cost"].unit, inp.metrics["Emissions"].unit
    rows = []
    for nf, g in deltas[deltas.Sample > 0].groupby("Named_Future", sort=False):
        rows.append({"Named future": lab.get(nf, nf), "Compared with": lab.get(reference, reference),
                     "Paired samples": len(g),
                     f"Δ cost, median (p10–p90), {cu}": _rng(g.Delta_Cost, digits["cost"] + 1),
                     f"Δ emissions, median (p10–p90), {eu}": _rng(g.Delta_Emissions, digits["emissions"]),
                     "Samples where it costs more (%)": int(round(100 * float((g.Delta_Cost > 0).mean())))})
    return pd.DataFrame(rows)


def discovery_table(results: list[dict], labels: dict) -> pd.DataFrame:
    """Table 4: one row per scenario-discovery run."""

    rows = []
    for r in results:
        b: Box = r["box"]
        rows.append({"Strategy": r["label"], "Failure criterion": r["criterion"],
                     "Vulnerable futures": int(r["n_vulnerable"]), "Futures analysed": int(r["n"]),
                     "Box definition": b.describe(labels), "Futures in box": b.n_in,
                     "Coverage (%)": round(100 * b.coverage), "Density (%)": round(100 * b.density),
                     "Restricted uncertainties": len(b.restricted)})
    return pd.DataFrame(rows)


def threshold_sensitivity(fm_raw: pd.DataFrame, inp: Inputs, thetas: list[float], budgets: list[tuple[str, float]]):
    """Table S2: robustness score (% acceptable) for a grid of thresholds."""

    rows = []
    lab = {f.future_id: f.label for f in inp.futures}
    for th in thetas:
        for bname, b in budgets:
            fm = add_regret(fm_raw, inp, th, b)
            row = {"θC (%)": th, "Emissions budget": bname, "BE value": round(b, 1)}
            for s in inp.strategies:
                g = evaluated(fm, s)
                row[lab[s]] = int(round(100 * float(g.Acceptable.mean()))) if len(g) else ""
            rows.append(row)
    return pd.DataFrame(rows)


def run_status(status: pd.DataFrame, inp: Inputs, leads: dict | None = None) -> pd.DataFrame:
    """Table S3: solved and unsolved futures per named future."""

    leads = leads or {}
    lab = {f.future_id: f.label for f in inp.futures}
    rows = []
    for nf, g in status.groupby("Named_Future", sort=False):
        bad = g[g.Status.astype(str).str.lower() != "solved"]
        rows.append({"Named future": lab.get(nf, nf), "Futures": len(g),
                     "Solved": int((g.Status.astype(str).str.lower() == "solved").sum()),
                     "Not solved": len(bad),
                     "Unsolved futures": ", ".join(bad.Future_ID.astype(str)),
                     "Leading lever (from Infeasibility_Diagnosis)": "; ".join(
                         f"{f}: {leads[f]}" for f in bad.Future_ID if f in leads)})
    return pd.DataFrame(rows)


def run_settings(manifest: dict, design: pd.DataFrame, inp: Inputs, budget: float, theta: float) -> pd.DataFrame:
    """Table S1: what was run and how it was judged."""

    xs = [c for c in design.columns if c not in ("Future_ID", "Named_Future", "Future_Name", "Sample")]
    named = design.Named_Future.nunique()
    samples = int(design.Sample.max()) if len(design) else 0
    rows = [
        ("Run name", manifest.get("run_name", "")),
        ("Root scenario", manifest.get("base_scenario", "")),
        ("Named futures", named),
        ("Samples per named future", samples),
        ("Central futures", int((design.Sample == 0).sum())),
        ("Total futures", len(design)),
        ("Sampled uncertainties", ", ".join(xs)),
        ("Sampling", "Latin Hypercube, uniform; same draw in every named future"),
        ("Random seed", manifest.get("random_seed", "")),
        ("Strategies compared for regret", ", ".join(inp.strategies)),
        ("Cost-regret threshold θC (%)", theta),
        (f"Emissions budget BE ({inp.metrics['Emissions'].unit})", round(budget, 1)),
        ("Emissions budget method", inp.thresholds.get("Emissions_Budget_Method", "")),
    ]
    return pd.DataFrame(rows, columns=["Setting", "Value"])
