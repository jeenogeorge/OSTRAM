"""Layer 1: choose between pathways by compiling several RDM runs.

Each run is the same RDM experiment (same futures, uncertainties, samples and
seed) on a different OSTRAM root, i.e. a different pathway. Every combination
of pathway and strategy future (A-F00 ... C-F02) is a candidate strategy, and
all of them are compared sample by sample, across runs.

Rules (Supplementary Sections S2.6 and S3 of the paper):

* A sample enters the comparison only when every combination solved in it.
  Samples left out are listed, with the combinations that did not solve.
* Cost regret is measured against the cheapest combination in the sample.
* Acceptable = cost regret <= theta_C and emissions <= B_E, with theta_C, B_E
  and the metric definitions taken from Paper_Analysis_Inputs.xlsx, so both
  layers use the same definitions. Stress futures (e.g. F03) are reported per
  pathway and tested against B_E only.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from . import figures, prim
from .inputs import Inputs, _blank, _num, _sheet, _txt
from .metrics import future_metrics, read_design, read_outputs, read_status

META = ("Future_ID", "Named_Future", "Future_Name", "Sample")


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------
@dataclass
class RunSpec:
    run: str
    pathway: str
    label: str
    colour: str
    order: int


@dataclass
class Layer1Inputs:
    path: Path
    setup: dict
    runs: list[RunSpec]
    discovery: list[dict]
    problems: list[str]


def read_layer1_inputs(path: Path | str) -> Layer1Inputs:
    path = Path(path)
    if not path.is_file():
        raise SystemExit(f"Layer 1 inputs workbook not found: {path}\n"
                         "Make one with: python diagnosis_for_rdm/make_layer1_inputs.py")
    problems: list[str] = []
    sdf = _sheet(path, "Setup", problems)
    setup = {_txt(r["Setting"]): r["Value"] for r in sdf.to_dict("records") if not _blank(r.get("Setting"))}
    if _blank(setup.get("Comparison_Name")):
        problems.append("Setup: Comparison_Name is empty.")

    runs = []
    for i, r in enumerate(_sheet(path, "Runs", problems).to_dict("records"), start=2):
        if _txt(r.get("Include"), "Y").upper() != "Y" or _blank(r.get("Run_Name")):
            continue
        pid = _txt(r.get("Pathway_ID"))
        if not pid or "-" in pid:
            problems.append(f"Runs row {i}: Pathway_ID must be a short code without '-' (e.g. A).")
        runs.append(RunSpec(_txt(r.get("Run_Name")), pid, _txt(r.get("Pathway_Label"), pid),
                            _txt(r.get("Colour"), "#7a7a7a"), int(_num(r.get("Order"), i))))
    if len(runs) < 2:
        problems.append("Runs: include at least two runs (Include = Y).")
    if len({r.pathway for r in runs}) != len(runs):
        problems.append("Runs: each included run needs its own Pathway_ID.")

    discovery = []
    for i, r in enumerate(_sheet(path, "Scenario_Discovery", problems).to_dict("records"), start=2):
        if _txt(r.get("Run"), "Y").upper() != "Y":
            continue
        crit = _txt(r.get("Criterion"), "Union").capitalize()
        if crit not in ("Union", "Cost", "Emissions"):
            problems.append(f"Scenario_Discovery row {i}: Criterion must be Union, Cost or Emissions.")
        discovery.append({"target": _txt(r.get("Target_Combination"), "Most_Robust"), "criterion": crit,
                          "plot": _txt(r.get("Make_Figure"), "N").upper() == "Y",
                          "x_axis": _txt(r.get("Plot_X")), "y_axis": _txt(r.get("Plot_Y"))})
    return Layer1Inputs(path, setup, sorted(runs, key=lambda r: r.order), discovery, problems)


# ---------------------------------------------------------------------------
# Compile
# ---------------------------------------------------------------------------
def check_designs(designs: dict[str, pd.DataFrame], xcols: list[str], tol: float = 1e-6) -> list[str]:
    """Every run must hold the same futures and the same sampled values."""

    problems = []
    ref_name, ref = next(iter(designs.items()))
    ref = ref.set_index("Future_ID").sort_index()
    for name, d in list(designs.items())[1:]:
        d = d.set_index("Future_ID").sort_index()
        if set(d.index) != set(ref.index):
            only_a = sorted(set(ref.index) - set(d.index))[:5]
            only_b = sorted(set(d.index) - set(ref.index))[:5]
            problems.append(f"{name} and {ref_name} hold different futures (e.g. only in {ref_name}: {only_a}; "
                            f"only in {name}: {only_b}).")
            continue
        if set(xcols) - set(d.columns):
            problems.append(f"{name} lacks uncertainties {sorted(set(xcols) - set(d.columns))}.")
            continue
        a = ref[xcols].apply(pd.to_numeric, errors="coerce")
        b = d.loc[ref.index, xcols].apply(pd.to_numeric, errors="coerce")
        diff = ((a - b).abs() > tol) & ~(a.isna() & b.isna())
        if diff.values.any():
            bad = diff.any(axis=1)
            problems.append(f"{name} and {ref_name} have different sampled values in {int(bad.sum())} futures "
                            f"(e.g. {', '.join(diff.index[bad][:3])}). Same Random_Seed, Samples_Per_Future and "
                            "Uncertainty_Table rows are needed.")
    return problems


def compile_runs(l1: Layer1Inputs, inp: Inputs, resolve, log=print):
    """Read every run, check they line up, return the pooled per-future table."""

    designs, frames, statuses = {}, [], []
    for r in l1.runs:
        ref = resolve(r.run)
        log(f"  {r.pathway}: {ref.label}  [{ref.path}]")
        d = read_design(ref.path)
        designs[r.run] = d
        st = read_status(ref.path, d).assign(Pathway=r.pathway, Run=r.run)
        statuses.append(st)
        fm = future_metrics(read_outputs(ref.path, inp), inp)
        frames.append(fm.assign(Pathway=r.pathway, Run=r.run))
    xcols = [c for c in next(iter(designs.values())).columns if c not in META]
    problems = check_designs(designs, xcols)
    if problems:
        raise SystemExit("The runs cannot be compared sample by sample:\n  - " + "\n  - ".join(problems))
    fm = pd.concat(frames, ignore_index=True)
    fm["Combination"] = fm.Pathway + "-" + fm.Named_Future
    fm = fm.merge(next(iter(designs.values()))[["Future_ID"] + xcols], on="Future_ID", how="left")
    return fm, pd.concat(statuses, ignore_index=True), xcols


def layer1_budget(fm: pd.DataFrame, inp: Inputs, reference: str) -> float:
    t = inp.thresholds
    method = str(t.get("Emissions_Budget_Method", "Value")).strip()
    if method == "Value":
        return float(t["Emissions_Budget_Value"])
    rows = fm[fm.Combination == reference]
    if rows.empty:
        raise SystemExit(f"Emissions budget: no solved futures for the reference combination {reference}.")
    if method == "Central_of":
        c = rows[rows.Sample == 0]
        if c.empty:
            raise SystemExit(f"Emissions budget: {reference} has no solved central future.")
        return float(c.Emissions.iloc[0])
    return float(np.percentile(rows[rows.Sample > 0].Emissions, float(t.get("Emissions_Budget_Percentile", 90))))


def assess(fm: pd.DataFrame, strategies: list[str], theta: float, budget: float) -> pd.DataFrame:
    """Regret and pass/fail across all strategy combinations, in complete samples only."""

    fm = fm.copy()
    strat = fm.Combination.isin(strategies)
    n = len(strategies)
    complete = fm[strat].groupby("Sample").Combination.transform("nunique") == n
    fm["Comparable"] = False
    fm.loc[strat, "Comparable"] = complete
    ok = strat & fm.Comparable
    best = fm[ok].groupby("Sample").Cost.transform("min")
    beste = fm[ok].groupby("Sample").Emissions.transform("min")
    fm.loc[ok, "Cost_Regret_pct"] = 100 * (fm.loc[ok, "Cost"] - best) / best
    fm.loc[ok, "Emissions_Regret"] = fm.loc[ok, "Emissions"] - beste
    fm["Fails_Cost"] = ok & (fm.Cost_Regret_pct > theta)
    fm["Fails_Emissions"] = fm.Emissions > budget
    fm["Acceptable"] = ~(fm.Fails_Cost | fm.Fails_Emissions)
    fm["Evaluated"] = ~strat | fm.Comparable
    fm["Role"] = np.where(strat, "Strategy", "Stress")
    return fm


def excluded_samples(fm: pd.DataFrame, statuses: pd.DataFrame, strategies: list[str]) -> pd.DataFrame:
    """Samples left out of the Layer 1 comparison and the combinations that did not solve in them."""

    st = statuses.assign(Combination=statuses.Pathway + "-" + statuses.Named_Future)
    st = st[st.Combination.isin(strategies) & (st.Sample > 0)]
    bad = st[st.Status.astype(str).str.lower() != "solved"]
    solved = set(zip(fm.Combination, fm.Sample))
    missing = st[[(c, s) not in solved for c, s in zip(st.Combination, st.Sample)]]
    bad = pd.concat([bad, missing]).drop_duplicates(["Combination", "Sample"])
    rows = [{"Sample": s, "Combinations not solved": ", ".join(sorted(g.Combination)),
             "Futures not solved": ", ".join(f"{r}: {f}" for r, f in sorted(zip(g.Run, g.Future_ID)))}
            for s, g in bad.groupby("Sample")]
    return pd.DataFrame(rows, columns=["Sample", "Combinations not solved", "Futures not solved"])


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------
def _rng(v, d=0):
    v = pd.Series(v).dropna()
    if v.empty:
        return ""
    p10, p50, p90 = np.percentile(v, [10, 50, 90])
    return f"{p50:,.{d}f} ({p10:,.{d}f}–{p90:,.{d}f})"


def robustness_table(fm, order, plab, tlab, inp, digits) -> pd.DataFrame:
    cu, eu = inp.metrics["Cost"].unit, inp.metrics["Emissions"].unit
    rows = []
    for combo in order:
        g = fm[(fm.Combination == combo) & (fm.Sample > 0) & fm.Evaluated]
        p, f = combo.split("-", 1)
        strat = (g.Role == "Strategy").all() if len(g) else True
        row = {"Combination": combo, "Pathway": plab.get(p, p), "Timing": tlab.get(f, f),
               "Role": "Strategy" if strat else "Stress", "Samples evaluated": len(g),
               f"Cost, median (p10–p90), {cu}": _rng(g.Cost, digits["cost"]),
               f"Emissions, median (p10–p90), {eu}": _rng(g.Emissions, digits["emissions"])}
        if strat and len(g):
            row.update({"Median cost regret (%)": round(float(g.Cost_Regret_pct.median()), 1),
                        "Max cost regret (%)": round(float(g.Cost_Regret_pct.max()), 1),
                        "Fails cost (%)": int(round(100 * g.Fails_Cost.mean())),
                        "Fails emissions (%)": int(round(100 * g.Fails_Emissions.mean())),
                        "Futures acceptable (%)": int(round(100 * g.Acceptable.mean()))})
        else:
            row.update({"Median cost regret (%)": "–", "Max cost regret (%)": "–", "Fails cost (%)": "–",
                        "Fails emissions (%)": int(round(100 * g.Fails_Emissions.mean())) if len(g) else "",
                        "Futures acceptable (%)": (f"{int(round(100 * (~g.Fails_Emissions).mean()))} "
                                                   "(emissions test only)") if len(g) else ""})
        rows.append(row)
    return pd.DataFrame(rows)


def ranking(fm: pd.DataFrame, strategies: list[str]) -> pd.DataFrame:
    g = fm[fm.Combination.isin(strategies) & fm.Comparable & (fm.Sample > 0)]
    r = g.groupby("Combination").agg(Acceptable_pct=("Acceptable", lambda s: 100 * s.mean()),
                                     Max_cost_regret_pct=("Cost_Regret_pct", "max"),
                                     Median_cost_regret_pct=("Cost_Regret_pct", "median"),
                                     Median_emissions=("Emissions", "median"))
    r = r.sort_values(["Acceptable_pct", "Max_cost_regret_pct"], ascending=[False, True])
    r.insert(0, "Rank", range(1, len(r) + 1))
    return r.reset_index().round(2)


def sensitivity(fm_raw, strategies, thetas, budgets, order) -> pd.DataFrame:
    rows = []
    for th in thetas:
        for bname, b in budgets:
            a = assess(fm_raw, strategies, th, b)
            row = {"θC (%)": th, "Emissions budget": bname, "BE value": round(b, 1)}
            for c in order:
                if c in strategies:
                    g = a[(a.Combination == c) & a.Comparable & (a.Sample > 0)]
                    row[c] = int(round(100 * g.Acceptable.mean())) if len(g) else ""
            rows.append(row)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------
def fig_tradeoff(fm, runs, markers, tlab, inp, budget, out_dir, name, formats, dpi):
    figures._style()
    plt = figures.plt
    fig, a = plt.subplots(figsize=(7.6, 5.2))
    g = fm[(fm.Sample > 0) & fm.Evaluated & (fm.Role == "Strategy")]
    for r in runs:
        for f, mk in markers.items():
            h = g[(g.Pathway == r.pathway) & (g.Named_Future == f)]
            if len(h):
                a.scatter(h.Cost, h.Emissions, s=20, marker=mk, color=r.colour, alpha=0.7, edgecolor="white", lw=0.5)
    a.axhline(budget, color=figures.INK, ls="--", lw=1)
    a.annotate("Emissions budget", (0.01, budget), xycoords=("axes fraction", "data"), xytext=(0, 4),
               textcoords="offset points", fontsize=8, color=figures.INK)
    for r in runs:
        a.scatter([], [], s=40, marker="s", color=r.colour, label=r.label)
    for f, mk in markers.items():
        a.scatter([], [], s=30, marker=mk, color="#9a9a9a", label=tlab.get(f, f))
    a.set_xlabel(f"Total discounted system cost ({inp.metrics['Cost'].unit})")
    a.set_ylabel(f"Cumulative CO₂ emissions ({inp.metrics['Emissions'].unit})")
    a.grid(color=figures.GRID)
    a.set_axisbelow(True)
    a.legend(frameon=False, fontsize=8, ncol=2, loc="best")
    fig.tight_layout()
    return figures._save(fig, out_dir, name, formats, dpi)


def fig_acceptable(table, runs, out_dir, name, formats, dpi):
    """Share of futures acceptable for every strategy combination, split into why the rest fail."""

    figures._style()
    plt = figures.plt
    t = table[table.Role == "Strategy"].copy()
    colour = {r.pathway: r.colour for r in runs}
    fig, a = plt.subplots(figsize=(7.6, 0.8 + 0.45 * len(t)))
    y = np.arange(len(t))[::-1]
    acc = t["Futures acceptable (%)"].astype(float).values
    a.barh(y, acc, color=[colour[c.split("-")[0]] for c in t.Combination], height=0.62)
    for yi, v, fc, fe in zip(y, acc, t["Fails cost (%)"], t["Fails emissions (%)"]):
        a.text(v + 1, yi, f"{v:.0f}%   (fails cost {fc}%, emissions {fe}%)", va="center", fontsize=8,
               color=figures.INK)
    a.set_yticks(y)
    a.set_yticklabels([f"{p} · {tm}" for p, tm in zip(t.Pathway, t.Timing)])
    a.set_xlim(0, 135)
    a.set_xticks([0, 25, 50, 75, 100])
    a.set_xlabel("Futures acceptable (%)")
    a.grid(axis="x", color=figures.GRID)
    a.set_axisbelow(True)
    fig.tight_layout()
    return figures._save(fig, out_dir, name, formats, dpi)


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------
def run_layer1(l1: Layer1Inputs, inp: Inputs, resolve, out_root: Path, log=print) -> dict:
    s = l1.setup
    out_dir = out_root / str(s["Comparison_Name"]).strip()
    fig_dir = out_dir / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    formats = [f.strip() for f in str(s.get("Figure_Formats") or "png").split(",") if f.strip()]
    dpi = int(_num(s.get("Figure_DPI"), 300))
    digits = {"cost": int(_num(inp.setup.get("Cost_Decimals"), 0)),
              "emissions": int(_num(inp.setup.get("Emissions_Decimals"), 0))}

    fm_raw, statuses, xcols = compile_runs(l1, inp, resolve, log)
    strat_f = [f.future_id for f in sorted(inp.futures, key=lambda f: f.order) if f.role == "Strategy"]
    stress_f = [f.future_id for f in sorted(inp.futures, key=lambda f: f.order) if f.role == "Stress"]
    strategies = [f"{r.pathway}-{f}" for r in l1.runs for f in strat_f]
    order = [f"{r.pathway}-{f}" for r in l1.runs for f in strat_f + stress_f]
    fm_raw = fm_raw[fm_raw.Combination.isin(order)]
    plab = {r.pathway: r.label for r in l1.runs}
    tlab = {f.future_id: f.label for f in inp.futures}
    markers = {f.future_id: f.marker for f in inp.futures if f.role == "Strategy"}

    reference = _txt(s.get("Reference_Combination"), strategies[0])
    theta = _num(inp.thresholds.get("Cost_Regret_Threshold_pct"), 3.0)
    budget = layer1_budget(fm_raw, inp, reference)
    fm = assess(fm_raw, strategies, theta, budget)
    excl = excluded_samples(fm, statuses, strategies)
    n_comp = fm[fm.Comparable & (fm.Sample > 0)].Sample.nunique()
    log(f"  {len(strategies)} strategy combinations; {n_comp} samples comparable, {len(excl)} left out; "
        f"θC = {theta}%, BE = {budget:,.1f} {inp.metrics['Emissions'].unit}")

    t3 = robustness_table(fm, order, plab, tlab, inp, digits)
    rank = ranking(fm, strategies)
    best = rank.Combination.iloc[0] if len(rank) else strategies[0]

    # Paired differences from the reference combination
    ref = fm[fm.Combination == reference].set_index("Sample")[["Cost", "Emissions"]]
    drows = []
    for c in order:
        if c == reference:
            continue
        g = fm[(fm.Combination == c) & (fm.Sample > 0)].set_index("Sample")[["Cost", "Emissions"]].join(
            ref, rsuffix="_ref", how="inner")
        if len(g):
            drows.append({"Combination": c, "Compared with": reference, "Paired samples": len(g),
                          f"Δ cost, median (p10–p90), {inp.metrics['Cost'].unit}":
                              _rng(g.Cost - g.Cost_ref, digits["cost"] + 1),
                          f"Δ emissions, median (p10–p90), {inp.metrics['Emissions'].unit}":
                              _rng(g.Emissions - g.Emissions_ref, digits["emissions"])})
    deltas = pd.DataFrame(drows)

    def lst(v, d):
        return [float(x) for x in str(v).replace(";", ",").split(",") if x.strip()] if not _blank(v) else d
    thetas = lst(inp.thresholds.get("Sensitivity_Cost_Regret_pct"), [1, theta, 5])
    shifts = lst(inp.thresholds.get("Sensitivity_Budget_Shift_pct"), [-10, 0, 10])
    budgets = [("central" if x == 0 else f"{x:+.0f}%", budget * (1 + x / 100)) for x in shifts]
    s2 = sensitivity(fm_raw, strategies, thetas, budgets, order)

    status_tab = (statuses.assign(Combination=statuses.Pathway + "-" + statuses.Named_Future)
                  .groupby(["Run", "Combination"], sort=False)
                  .agg(Futures=("Future_ID", "size"),
                       Solved=("Status", lambda x: int((x.astype(str).str.lower() == "solved").sum())))
                  .reset_index())
    status_tab["Not solved"] = status_tab.Futures - status_tab.Solved

    # Scenario discovery
    alpha = _num(inp.prim.get("Peel_Alpha"), 0.05)
    min_mass = _num(inp.prim.get("Min_Mass"), 0.05)
    dens = _num(inp.prim.get("Density_Threshold"), 0.8)
    max_dims = int(_num(inp.prim.get("Max_Restricted_Dims"), 0)) or None
    labels = dict(inp.labels)
    disc, trajs, made = [], {}, []
    for d in l1.discovery:
        target = best if d["target"].lower() in ("most_robust", "best", "") else d["target"]
        if target not in strategies:
            log(f"  scenario discovery: {target} is not a strategy combination, skipped")
            continue
        g = fm[(fm.Combination == target) & fm.Comparable & (fm.Sample > 0)].dropna(subset=xcols)
        y = {"Union": ~g.Acceptable, "Cost": g.Fails_Cost, "Emissions": g.Fails_Emissions}[d["criterion"]].values
        if y.sum() == 0:
            log(f"  scenario discovery {target} / {d['criterion']}: no vulnerable futures, skipped")
            continue
        X = g[xcols].reset_index(drop=True)
        box, traj = prim.search(X, y, alpha, min_mass, dens, max_dims)
        trajs[f"{target}_{d['criterion']}"] = prim.trajectory_frame(traj)
        disc.append({"Combination": target, "Failure criterion": d["criterion"],
                     "Vulnerable futures": int(y.sum()), "Futures analysed": len(g),
                     "Box definition": box.describe(labels), "Futures in box": box.n_in,
                     "Coverage (%)": round(100 * box.coverage), "Density (%)": round(100 * box.density)})
        log(f"  scenario discovery {target} / {d['criterion']}: {box.describe(labels)} "
            f"(cov {box.coverage:.0%}, dens {box.density:.0%})")
        if d["plot"]:
            xa = d["x_axis"] or (box.restricted + xcols)[0]
            ya = d["y_axis"] or next(c for c in box.restricted + xcols if c != xa)
            made += figures.discovery(X, y, box, xa, ya, labels, d["criterion"], fig_dir,
                                      f"FigL1_discovery_{target}_{d['criterion']}", formats, dpi)
    s7 = pd.DataFrame(disc)

    made += fig_tradeoff(fm, l1.runs, markers, tlab, inp, budget, fig_dir, "Fig2a_L1_tradeoff", formats, dpi)
    made += fig_acceptable(t3, l1.runs, fig_dir, "Fig2b_L1_acceptable", formats, dpi)

    sheets = {"Table3_L1_Robustness": t3, "L1_Ranking": rank, "L1_Differences": deltas,
              "TableS7_L1_Discovery": s7, "TableS2_L1_Threshold_Sens": s2,
              "L1_Excluded_Samples": excl, "L1_Run_Status": status_tab, "L1_Future_Metrics": fm}
    for k, v in trajs.items():
        sheets[f"PRIM_{k}"[:31]] = v
    with pd.ExcelWriter(out_dir / "Layer1_Tables.xlsx", engine="openpyxl") as w:
        for name, df in sheets.items():
            df.to_excel(w, sheet_name=name[:31], index=False)
            ws = w.sheets[name[:31]]
            for i, col in enumerate(df.columns, start=1):
                width = min(60, max(10, len(str(col)) + 2, *(len(str(x)) + 2 for x in df[col].head(200))))
                ws.column_dimensions[ws.cell(1, i).column_letter].width = width
    for name, df in sheets.items():
        df.to_csv(out_dir / f"{name}.csv", index=False, encoding="utf-8-sig")
    shutil.copy2(l1.path, out_dir / "Layer1_Inputs_used.xlsx")
    shutil.copy2(inp.path, out_dir / "Paper_Analysis_Inputs_used.xlsx")

    lines = ["# Key numbers for Layer 1 (pathway choice)", "",
             f"Runs: {', '.join(f'{r.pathway} = {r.run}' for r in l1.runs)}.",
             f"Thresholds: θC = {theta}%; BE = {budget:,.1f} {inp.metrics['Emissions'].unit}.",
             f"Samples compared: {n_comp}; left out because a combination did not solve: {len(excl)}"
             + (f" (samples {', '.join(map(str, excl.Sample.tolist()[:15]))}{' …' if len(excl) > 15 else ''})."
                if len(excl) else "."), "", "Ranking (share of futures acceptable, then maximum cost regret):"]
    for r in rank.itertuples():
        lines.append(f"{r.Rank}. {r.Combination}: acceptable in {r.Acceptable_pct:.0f}%, max cost regret "
                     f"{r.Max_cost_regret_pct:.1f}%, median emissions {r.Median_emissions:,.0f}.")
    if len(s7):
        lines += ["", "Scenario discovery:"]
        for r in s7.to_dict("records"):
            lines.append(f"- {r['Combination']}, {r['Failure criterion'].lower()}: {r['Vulnerable futures']} of "
                         f"{r['Futures analysed']} vulnerable; box {r['Box definition']}, coverage "
                         f"{r['Coverage (%)']}%, density {r['Density (%)']}%.")
    (out_dir / "Key_Numbers_Layer1.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    log(f"  wrote {len(sheets)} tables and {len(made)} figure files to {out_dir}")
    return {"out_dir": out_dir, "tables": out_dir / "Layer1_Tables.xlsx", "figures": made,
            "key_numbers": out_dir / "Key_Numbers_Layer1.md", "best": best}
