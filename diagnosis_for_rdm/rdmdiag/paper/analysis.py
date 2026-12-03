"""Run the paper analysis on one RDM run folder."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import figures, prim, tables
from .inputs import Inputs
from .metrics import (add_regret, emissions_budget, evaluated, future_metrics, paired_deltas, read_design,
                      read_outputs, read_status)

META = ("Future_ID", "Named_Future", "Future_Name", "Sample")


def _num(v, default):
    try:
        return float(v) if v is not None and str(v).strip() != "" and not pd.isna(v) else default
    except (TypeError, ValueError):
        return default


def _list(v, default):
    if v is None or (isinstance(v, float) and pd.isna(v)) or str(v).strip() == "":
        return default
    return [float(x) for x in str(v).replace(";", ",").split(",") if x.strip()]


def _leads(run_dir: Path) -> dict:
    """Suspect levers per unsolved future, from run_diagnosis.py's Infeasibility_Diagnosis.xlsx."""

    path = run_dir / "diagnosis" / "Infeasibility_Diagnosis.xlsx"
    if not path.is_file():
        return {}
    try:
        raw = pd.read_excel(path, sheet_name="Summary", header=None)
        hdr = raw.index[raw.iloc[:, 0].astype(str) == "Future_ID"]
        if not len(hdr):
            return {}
        df = raw.iloc[hdr[0] + 1:].set_axis(raw.iloc[hdr[0]].astype(str), axis=1)
        return {r.Future_ID: r.Suspect_Levers for r in df.itertuples() if str(r.Suspect_Levers) not in ("", "nan")}
    except Exception:  # the summary is a convenience, never a reason to stop
        return {}


def _labels(design: pd.DataFrame, inp: Inputs, run_dir: Path) -> dict:
    """Uncertainty labels: the inputs workbook first, then the run's interface.xlsx."""

    labels = dict(inp.labels)
    iface = run_dir / "interface.xlsx"
    if iface.is_file():
        try:
            ut = pd.read_excel(iface, sheet_name="Uncertainty_Table")
            key = "X_Num" if "X_Num" in ut else ("X_ID" if "X_ID" in ut else None)
            name = "X_Category" if "X_Category" in ut else ("Name" if "Name" in ut else None)
            if key and name:
                for r in ut[[key, name]].dropna().itertuples(index=False):
                    k = str(r[0]).strip()
                    k = f"X{k}" if k.isdigit() else k
                    labels.setdefault(k, str(r[1]))
        except Exception:
            pass
    return labels


def run(run_dir: Path, inp: Inputs, out_dir: Path | None = None, log=print) -> dict:
    run_dir = Path(run_dir)
    out_dir = Path(out_dir) if out_dir else run_dir / "diagnosis" / str(inp.setup.get("Output_Subfolder") or "paper")
    out_dir.mkdir(parents=True, exist_ok=True)
    fig_dir = out_dir / "figures"
    fig_dir.mkdir(exist_ok=True)

    formats = [f.strip() for f in str(inp.setup.get("Figure_Formats") or "png").split(",") if f.strip()]
    dpi = int(_num(inp.setup.get("Figure_DPI"), 300))
    digits = {"cost": int(_num(inp.setup.get("Cost_Decimals"), 0)),
              "emissions": int(_num(inp.setup.get("Emissions_Decimals"), 0))}
    reference = str(inp.setup.get("Reference_Future") or inp.strategies[0]).strip()

    manifest = json.loads((run_dir / "rdm_manifest.json").read_text(encoding="utf-8"))
    design = read_design(run_dir)
    status = read_status(run_dir, design)
    xcols = [c for c in design.columns if c not in META]
    labels = _labels(design, inp, run_dir)

    log("  reading RDM_Outputs.csv ...")
    ic = inp.figures.get("FigS1", {})
    cap_var = "TotalCapacityAnnual"
    outputs = read_outputs(run_dir, inp, extra_vars=[cap_var] if ic.get("make") else [])

    # ---- metrics ----------------------------------------------------------
    fm_raw = future_metrics(outputs, inp)
    fm_raw = fm_raw[fm_raw.Named_Future.isin([f.future_id for f in inp.included])]
    theta = _num(inp.thresholds.get("Cost_Regret_Threshold_pct"), 3.0)
    budget = emissions_budget(fm_raw, inp)
    fm = add_regret(fm_raw, inp, theta, budget)
    fm = fm.merge(design[["Future_ID"] + xcols], on="Future_ID", how="left")
    deltas = paired_deltas(fm, reference)
    log(f"  {len(fm)} solved futures; θC = {theta}%, BE = {budget:,.1f} {inp.metrics['Emissions'].unit}")

    # ---- tables -----------------------------------------------------------
    t3 = tables.robustness_summary(fm, inp, digits)
    td = tables.deltas_summary(deltas, inp, reference, digits)
    s1 = tables.run_settings(manifest, design, inp, budget, theta)
    s3 = tables.run_status(status, inp, _leads(run_dir))

    thetas = _list(inp.thresholds.get("Sensitivity_Cost_Regret_pct"), [1, theta, 5])
    shifts = _list(inp.thresholds.get("Sensitivity_Budget_Shift_pct"), [-10, 0, 10])
    budgets = [(("central" if s == 0 else f"{s:+.0f}%"), budget * (1 + s / 100)) for s in shifts]
    s2 = tables.threshold_sensitivity(fm_raw, inp, thetas, budgets)

    # ---- scenario discovery ----------------------------------------------
    alpha = _num(inp.prim.get("Peel_Alpha"), 0.05)
    min_mass = _num(inp.prim.get("Min_Mass"), 0.05)
    dens = _num(inp.prim.get("Density_Threshold"), 0.8)
    max_dims = inp.prim.get("Max_Restricted_Dims")
    max_dims = int(_num(max_dims, 0)) or None
    disc, trajs = [], {}
    for d in inp.discovery:
        g = evaluated(fm, d["target"]).dropna(subset=xcols)
        y = {"Union": ~g.Acceptable, "Cost": g.Fails_Cost, "Emissions": g.Fails_Emissions}[d["criterion"]].values
        if y.sum() == 0:
            log(f"  scenario discovery {d['target']} / {d['criterion']}: no vulnerable futures, skipped")
            continue
        box, traj = prim.search(g[xcols].reset_index(drop=True), y, alpha, min_mass, dens, max_dims)
        key = f"{d['target']}_{d['criterion']}"
        trajs[key] = prim.trajectory_frame(traj)
        disc.append({**d, "label": inp.spec(d["target"]).label, "box": box, "n": len(g),
                     "n_vulnerable": int(y.sum()), "X": g[xcols].reset_index(drop=True), "y": y})
        log(f"  scenario discovery {key}: {box.describe(labels)} (cov {box.coverage:.0%}, dens {box.density:.0%})")
    t4 = tables.discovery_table(disc, labels)

    # ---- figures ----------------------------------------------------------
    made = []

    def want(fid):
        return inp.figures.get(fid, {"make": True}).get("make", True)

    def fname(fid, default):
        return inp.figures.get(fid, {}).get("file") or default

    if want("Fig2"):
        made += figures.spread(fm, inp, budget, fig_dir, fname("Fig2", "Fig2_spread"), formats, dpi)
    if want("Fig3"):
        made += figures.tradeoff(fm, inp, budget, fig_dir, fname("Fig3", "Fig3_tradeoff"), formats, dpi)
    if want("Fig4"):
        for r in disc:
            if not r["plot"]:
                continue
            xa = r["x_axis"] or (r["box"].restricted + xcols)[0]
            ya = r["y_axis"] or next(c for c in r["box"].restricted + xcols if c != xa)
            made += figures.discovery(r["X"], r["y"], r["box"], xa, ya, labels, r["criterion"], fig_dir,
                                      f"{fname('Fig4', 'Fig4_discovery')}_{r['target']}_{r['criterion']}",
                                      formats, dpi)
    if want("FigS1"):
        tech = ic.get("option") or "TRNBGDXXINDEA"
        made += figures.interconnector(outputs, inp, tech, cap_var, fig_dir, fname("FigS1", "FigS1_interconnector"),
                                       formats, dpi)
    drivers_score = None
    if want("FigS2") and disc:
        r = disc[0]
        g = evaluated(fm, r["target"]).dropna(subset=xcols)
        target = g.Cost_Regret_pct if g.Cost_Regret_pct.std() > 0 else g.Emissions
        p, drivers_score = figures.drivers(g[xcols], target, labels,
                                           f"|Spearman correlation| with {r['label']} cost regret",
                                           fig_dir, fname("FigS2", "FigS2_drivers"), formats, dpi)
        made += p

    # ---- write ------------------------------------------------------------
    sheets = {"Table3_Robustness": t3, "Table_Cost_of_Delay": td, "Table4_Scenario_Discovery": t4,
              "TableS1_Run_Settings": s1, "TableS2_Threshold_Sens": s2, "TableS3_Run_Status": s3,
              "Future_Metrics": fm}
    for k, v in trajs.items():
        sheets[f"PRIM_{k}"[:31]] = v
    if drivers_score is not None:
        sheets["Drivers"] = drivers_score.rename("abs_spearman").reset_index().rename(columns={"index": "X"})
    xlsx = out_dir / "Paper_Tables.xlsx"
    with pd.ExcelWriter(xlsx, engine="openpyxl") as w:
        for name, df in sheets.items():
            df.to_excel(w, sheet_name=name[:31], index=False)
            ws = w.sheets[name[:31]]
            for i, col in enumerate(df.columns, start=1):
                width = min(60, max(10, len(str(col)) + 2, *(len(str(x)) + 2 for x in df[col].head(200))))
                ws.column_dimensions[ws.cell(1, i).column_letter].width = width
    for name, df in sheets.items():
        df.to_csv(out_dir / f"{name}.csv", index=False, encoding="utf-8-sig")

    numbers = key_numbers(fm, deltas, inp, reference, theta, budget, disc, labels, digits)
    (out_dir / "Key_Numbers.md").write_text(numbers, encoding="utf-8")
    log(f"  wrote {len(sheets)} tables and {len(made)} figure files to {out_dir}")
    return {"out_dir": out_dir, "tables": xlsx, "figures": made, "key_numbers": out_dir / "Key_Numbers.md"}


def key_numbers(fm, deltas, inp, reference, theta, budget, disc, labels, digits) -> str:
    """Sentences with the numbers the paper's text needs, ready to paste."""

    cu, eu = inp.metrics["Cost"].unit, inp.metrics["Emissions"].unit
    lab = {f.future_id: f.label for f in inp.futures}
    L = ["# Key numbers for the text", "",
         f"Thresholds: θC = {theta}% cost regret; BE = {budget:,.1f} {eu}.", ""]
    for s in inp.included:
        g = evaluated(fm, s.future_id)
        if g.empty:
            continue
        line = (f"- {s.label}: cost median {g.Cost.median():,.{digits['cost']}f} {cu} "
                f"(p10–p90 {g.Cost.quantile(.1):,.{digits['cost']}f}–{g.Cost.quantile(.9):,.{digits['cost']}f}); "
                f"emissions median {g.Emissions.median():,.0f} {eu}")
        if s.role == "Strategy":
            line += (f"; acceptable in {100 * g.Acceptable.mean():.0f}% of {len(g)} futures evaluated "
                     f"(fail cost {int(g.Fails_Cost.sum())}, fail emissions {int(g.Fails_Emissions.sum())}, "
                     f"both {int((g.Fails_Cost & g.Fails_Emissions).sum())}); max cost regret {g.Cost_Regret_pct.max():.1f}%")
        L.append(line + ".")
    if not deltas.empty:
        L += ["", f"Paired differences from {lab.get(reference, reference)} (same sample):"]
        for nf, g in deltas[deltas.Sample > 0].groupby("Named_Future", sort=False):
            q = g.Delta_Cost.quantile([.1, .5, .9]).values
            e = g.Delta_Emissions.quantile([.1, .5, .9]).values
            L.append(f"- {lab.get(nf, nf)}: Δcost median {q[1]:,.1f} {cu} (p10–p90 {q[0]:,.1f}–{q[2]:,.1f}); "
                     f"Δemissions median {e[1]:,.0f} {eu} (p10–p90 {e[0]:,.0f}–{e[2]:,.0f}).")
    if disc:
        L += ["", "Scenario discovery:"]
        for r in disc:
            b = r["box"]
            L.append(f"- {r['label']}, {r['criterion'].lower()} criterion: {r['n_vulnerable']} of {r['n']} futures "
                     f"vulnerable; box {b.describe(labels)} holds {b.n_in} futures, coverage {b.coverage:.0%}, "
                     f"density {b.density:.0%}.")
    return "\n".join(L) + "\n"
