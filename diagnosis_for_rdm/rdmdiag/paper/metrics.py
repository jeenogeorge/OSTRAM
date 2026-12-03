"""One cost and one emissions number per future, then regret and satisficing.

Definitions (Supplementary Section S3 of the paper):

* Cost C(f, s): the Cost metric's variable summed over its years (and filter), times Scale.
* Emissions E(f, s): the same for the Emissions metric.
* Cost regret, among Strategy futures of the same sample s:
      R_C(f, s) = 100 * (C(f, s) - min_f' C(f', s)) / min_f' C(f', s)        [%]
* Emissions regret: R_E(f, s) = E(f, s) - min_f' E(f', s)                    [metric unit]
* Acceptable (Strategy): R_C <= theta_C and E <= B_E.  (Stress futures: E <= B_E only.)
* Robustness score: share of a named future's sampled futures that are acceptable.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .inputs import Inputs, MetricSpec

ID = ["Future_ID", "Named_Future", "Sample"]


# ---------------------------------------------------------------------------
# Reading the run
# ---------------------------------------------------------------------------
def read_design(run_dir: Path) -> pd.DataFrame:
    df = pd.read_csv(run_dir / "RDM_Experiment_Design.csv")
    df["Sample"] = pd.to_numeric(df["Sample"], errors="coerce").fillna(0).astype(int)
    return df


def read_status(run_dir: Path, design: pd.DataFrame) -> pd.DataFrame:
    path = run_dir / "RDM_Run_Status.csv"
    if path.is_file():
        st = pd.read_csv(path)
        st["Sample"] = pd.to_numeric(st["Sample"], errors="coerce").fillna(0).astype(int)
        return st
    st = design[ID].copy()
    st["Status"] = "unknown"
    return st


def read_outputs(run_dir: Path, inp: Inputs, extra_vars: list[str] = ()) -> pd.DataFrame:
    """Read only the columns the paper needs; RDM_Outputs.csv can be very large."""

    path = run_dir / "RDM_Outputs.csv"
    if not path.is_file():
        raise SystemExit(f"No RDM_Outputs.csv in {run_dir}. Run 'rdm collect' first.")
    header = set(pd.read_csv(path, nrows=0).columns)
    want = set(ID) | {"YEAR", "TECHNOLOGY"} | set(extra_vars)
    for m in inp.metrics.values():
        want.add(m.variable)
        if m.filter_column:
            want.add(m.filter_column)
    want.add("EMISSION")
    missing = {m.variable for m in inp.metrics.values()} - header
    if missing:
        raise SystemExit(f"RDM_Outputs.csv has no column(s) {sorted(missing)}. Tick them "
                         "Export = Y on the interface's Outputs sheet and re-run 'rdm collect'.")
    df = pd.read_csv(path, usecols=sorted(want & header), low_memory=False)
    df["Sample"] = pd.to_numeric(df["Sample"], errors="coerce").fillna(0).astype(int)
    if "YEAR" in df:
        df["YEAR"] = pd.to_numeric(df["YEAR"], errors="coerce")
    return df


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------
def _metric_rows(df: pd.DataFrame, m: MetricSpec) -> pd.DataFrame:
    sub = df[df[m.variable].notna()]
    if m.filter_column and m.filter_values and m.filter_column in sub:
        sub = sub[sub[m.filter_column].astype(str).isin(m.filter_values)]
    if "YEAR" in sub:
        if m.year_from:
            sub = sub[sub.YEAR >= m.year_from]
        if m.year_to:
            sub = sub[sub.YEAR <= m.year_to]
    return sub


def future_metrics(outputs: pd.DataFrame, inp: Inputs) -> pd.DataFrame:
    """One row per solved future: Cost, Emissions, and emissions by country."""

    cm, em = inp.metrics["Cost"], inp.metrics["Emissions"]
    cost = _metric_rows(outputs, cm).groupby("Future_ID")[cm.variable].sum() * cm.scale
    erows = _metric_rows(outputs, em)
    emis = erows.groupby("Future_ID")[em.variable].sum() * em.scale
    out = outputs.drop_duplicates("Future_ID").set_index("Future_ID")[["Named_Future", "Sample"]]
    out = out.join(cost.rename("Cost")).join(emis.rename("Emissions"))
    if "EMISSION" in erows and erows["EMISSION"].notna().any():
        by_c = (erows.assign(Country=erows["EMISSION"].astype(str).str[-3:])
                .pivot_table(index="Future_ID", columns="Country", values=em.variable, aggfunc="sum") * em.scale)
        out = out.join(by_c.add_prefix("Emissions_"))
    return out.reset_index()


def emissions_budget(fm: pd.DataFrame, inp: Inputs, scale: float = 1.0) -> float:
    t = inp.thresholds
    method = str(t.get("Emissions_Budget_Method", "Value")).strip()
    if method == "Value":
        b = float(t["Emissions_Budget_Value"])
    else:
        ref = str(t.get("Emissions_Budget_Reference_Future")).strip()
        rows = fm[fm.Named_Future == ref]
        if rows.empty:
            raise SystemExit(f"Emissions budget: no solved futures for {ref}.")
        if method == "Central_of":
            central = rows[rows.Sample == 0]
            if central.empty:
                raise SystemExit(f"Emissions budget: {ref} has no solved central future (Sample 0).")
            b = float(central.Emissions.iloc[0])
        else:
            pct = float(t.get("Emissions_Budget_Percentile", 90))
            b = float(np.percentile(rows[rows.Sample > 0].Emissions, pct))
    return b * scale


def add_regret(fm: pd.DataFrame, inp: Inputs, theta_c: float, budget: float) -> pd.DataFrame:
    fm = fm.copy()
    strat = fm.Named_Future.isin(inp.strategies)
    best_c = fm[strat].groupby("Sample").Cost.transform("min")
    best_e = fm[strat].groupby("Sample").Emissions.transform("min")
    fm.loc[strat, "Cost_Regret_pct"] = 100 * (fm.loc[strat, "Cost"] - best_c) / best_c
    fm.loc[strat, "Emissions_Regret"] = fm.loc[strat, "Emissions"] - best_e
    # A sample is only comparable when every strategy solved in it.
    n_strat = len(inp.strategies)
    complete = fm[strat].groupby("Sample").Named_Future.transform("nunique") == n_strat
    fm["Comparable"] = False
    fm.loc[strat, "Comparable"] = complete
    fm.loc[strat & ~fm["Comparable"], ["Cost_Regret_pct", "Emissions_Regret"]] = np.nan
    fm["Fails_Cost"] = strat & (fm["Cost_Regret_pct"] > theta_c)
    fm["Fails_Emissions"] = fm["Emissions"] > budget
    fm["Acceptable"] = ~(fm["Fails_Cost"] | fm["Fails_Emissions"])
    fm["Role"] = fm.Named_Future.map({f.future_id: f.role for f in inp.futures}).fillna("Exclude")
    # Strategies are judged only in samples where every strategy solved.
    fm["Evaluated"] = ~strat | fm["Comparable"]
    return fm


def evaluated(fm: pd.DataFrame, named: str) -> pd.DataFrame:
    """Sampled futures of one named future that enter the statistics."""

    return fm[(fm.Named_Future == named) & (fm.Sample > 0) & fm.Evaluated]


def paired_deltas(fm: pd.DataFrame, reference: str) -> pd.DataFrame:
    """Cost and emissions of each named future minus the reference, sample by sample."""

    ref = fm[fm.Named_Future == reference].set_index("Sample")[["Cost", "Emissions"]]
    rows = []
    for nf, g in fm[fm.Named_Future != reference].groupby("Named_Future"):
        g = g.set_index("Sample")[["Cost", "Emissions"]].join(ref, rsuffix="_ref", how="inner")
        g = g.assign(Named_Future=nf, Delta_Cost=g.Cost - g.Cost_ref, Delta_Emissions=g.Emissions - g.Emissions_ref)
        rows.append(g.reset_index()[["Named_Future", "Sample", "Delta_Cost", "Delta_Emissions"]])
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()
