"""Read and check ``Paper_Analysis_Inputs.xlsx``.

Every sheet is read into a plain Python structure so the rest of the code never
touches openpyxl. Problems are collected and reported together, each with its
sheet and row, before anything is computed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

ROLES = ("Strategy", "Stress", "Exclude")
CRITERIA = ("Union", "Cost", "Emissions")
B_E_METHODS = ("Value", "Central_of", "Percentile_of")


@dataclass
class FutureSpec:
    future_id: str
    label: str
    role: str
    colour: str
    marker: str
    order: int


@dataclass
class MetricSpec:
    name: str              # "Cost" or "Emissions"
    variable: str          # column of RDM_Outputs.csv
    filter_column: str     # e.g. EMISSION; "" = no filter
    filter_values: list[str]
    year_from: int | None
    year_to: int | None
    scale: float           # multiply the summed value by this
    unit: str


@dataclass
class Inputs:
    path: Path
    setup: dict
    futures: list[FutureSpec]
    metrics: dict[str, MetricSpec]
    thresholds: dict
    discovery: list[dict]
    prim: dict
    labels: dict[str, str]
    figures: dict[str, dict]
    problems: list[str] = field(default_factory=list)

    # ---- convenience -------------------------------------------------------
    @property
    def strategies(self) -> list[str]:
        return [f.future_id for f in sorted(self.futures, key=lambda f: f.order) if f.role == "Strategy"]

    @property
    def included(self) -> list[FutureSpec]:
        return [f for f in sorted(self.futures, key=lambda f: f.order) if f.role != "Exclude"]

    def spec(self, future_id: str) -> FutureSpec | None:
        return next((f for f in self.futures if f.future_id == future_id), None)


def _sheet(path: Path, name: str, problems: list[str]) -> pd.DataFrame:
    try:
        df = pd.read_excel(path, sheet_name=name, dtype=object)
    except ValueError:
        problems.append(f"Sheet '{name}' is missing.")
        return pd.DataFrame()
    df.columns = [str(c).strip() for c in df.columns]
    return df.dropna(how="all")


def _blank(v) -> bool:
    return v is None or (isinstance(v, float) and pd.isna(v)) or str(v).strip() == ""


def _txt(v, default: str = "") -> str:
    return default if _blank(v) else str(v).strip()


def _num(v, default=None):
    if _blank(v):
        return default
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _keyvalue(df: pd.DataFrame, sheet: str, problems: list[str]) -> dict:
    if df.empty:
        return {}
    if not {"Setting", "Value"} <= set(df.columns):
        problems.append(f"Sheet '{sheet}' needs the columns Setting and Value.")
        return {}
    return {_txt(r.Setting): r.Value for r in df.itertuples() if not _blank(r.Setting)}


def read_inputs(path: Path | str) -> Inputs:
    path = Path(path)
    if not path.is_file():
        raise SystemExit(f"Inputs workbook not found: {path}\n"
                         "Make one with: python diagnosis_for_rdm/make_paper_inputs.py")
    problems: list[str] = []

    setup = _keyvalue(_sheet(path, "Setup", problems), "Setup", problems)
    thresholds = _keyvalue(_sheet(path, "Thresholds", problems), "Thresholds", problems)
    prim = _keyvalue(_sheet(path, "PRIM_Settings", problems), "PRIM_Settings", problems)

    # Futures
    futures: list[FutureSpec] = []
    fdf = _sheet(path, "Futures", problems)
    for i, r in enumerate(fdf.to_dict("records"), start=2):
        fid = _txt(r.get("Future_ID"))
        if not fid:
            continue
        role = _txt(r.get("Role"), "Strategy").capitalize()
        if role not in ROLES:
            problems.append(f"Futures row {i}: Role '{role}' is not one of {', '.join(ROLES)}.")
        futures.append(FutureSpec(fid, _txt(r.get("Label"), fid), role, _txt(r.get("Colour"), "#7a7a7a"),
                                  _txt(r.get("Marker"), "o"), int(_num(r.get("Order"), i))))
    if not any(f.role == "Strategy" for f in futures):
        problems.append("Futures: at least one future needs Role = Strategy.")

    # Metrics
    metrics: dict[str, MetricSpec] = {}
    mdf = _sheet(path, "Metrics", problems)
    for i, r in enumerate(mdf.to_dict("records"), start=2):
        name = _txt(r.get("Metric"))
        if not name:
            continue
        vals = [v.strip() for v in _txt(r.get("Filter_Values")).replace(";", ",").split(",") if v.strip()]
        yf, yt = _num(r.get("Year_From")), _num(r.get("Year_To"))
        metrics[name] = MetricSpec(name, _txt(r.get("Variable")), _txt(r.get("Filter_Column")), vals,
                                   int(yf) if yf else None, int(yt) if yt else None,
                                   _num(r.get("Scale"), 1.0), _txt(r.get("Unit_Label")))
        if not metrics[name].variable:
            problems.append(f"Metrics row {i}: Variable is empty.")
    for need in ("Cost", "Emissions"):
        if need not in metrics:
            problems.append(f"Metrics: a row with Metric = {need} is required.")

    # Thresholds
    if _num(thresholds.get("Cost_Regret_Threshold_pct")) is None:
        problems.append("Thresholds: Cost_Regret_Threshold_pct must be a number (e.g. 3).")
    method = _txt(thresholds.get("Emissions_Budget_Method"), "Value")
    if method not in B_E_METHODS:
        problems.append(f"Thresholds: Emissions_Budget_Method must be one of {', '.join(B_E_METHODS)}.")
    if method == "Value" and _num(thresholds.get("Emissions_Budget_Value")) is None:
        problems.append("Thresholds: Emissions_Budget_Value is needed when the method is Value.")
    if method in ("Central_of", "Percentile_of") and not _txt(thresholds.get("Emissions_Budget_Reference_Future")):
        problems.append("Thresholds: Emissions_Budget_Reference_Future is needed for this method.")

    # Scenario discovery
    discovery = []
    ddf = _sheet(path, "Scenario_Discovery", problems)
    for i, r in enumerate(ddf.to_dict("records"), start=2):
        if _txt(r.get("Run"), "Y").upper() != "Y" or not _txt(r.get("Target_Future")):
            continue
        crit = _txt(r.get("Criterion"), "Union").capitalize()
        if crit not in CRITERIA:
            problems.append(f"Scenario_Discovery row {i}: Criterion must be one of {', '.join(CRITERIA)}.")
        discovery.append({"target": _txt(r.get("Target_Future")), "criterion": crit,
                          "x_axis": _txt(r.get("Plot_X")), "y_axis": _txt(r.get("Plot_Y")),
                          "plot": _txt(r.get("Make_Figure"), "N").upper() == "Y"})

    # Labels
    labels = {}
    ldf = _sheet(path, "Uncertainty_Labels", problems)
    for r in ldf.to_dict("records"):
        x = _txt(r.get("X_Num"))
        if x:
            labels[x] = _txt(r.get("Label"), x)

    # Figures
    figures = {}
    gdf = _sheet(path, "Figures", problems)
    for r in gdf.to_dict("records"):
        fid = _txt(r.get("Figure_ID"))
        if fid:
            figures[fid] = {"make": _txt(r.get("Make"), "Y").upper() == "Y",
                            "file": _txt(r.get("File_Name"), fid), "option": _txt(r.get("Option")),
                            "caption": _txt(r.get("Caption"))}

    inp = Inputs(path, setup, futures, metrics, thresholds, discovery, prim, labels, figures, problems)
    for d in discovery:
        if d["target"] not in {f.future_id for f in futures}:
            problems.append(f"Scenario_Discovery: target {d['target']} is not on the Futures sheet.")
        elif inp.spec(d["target"]).role != "Strategy":
            problems.append(f"Scenario_Discovery: target {d['target']} must be a Strategy "
                            "(regret is only defined between strategies).")
    return inp


def check(inp: Inputs) -> None:
    if inp.problems:
        msg = "\n  - ".join(inp.problems)
        raise SystemExit(f"Problems in {inp.path.name}:\n  - {msg}")
