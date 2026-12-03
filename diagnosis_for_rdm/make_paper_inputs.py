# -*- coding: utf-8 -*-
"""
make_paper_inputs.py — write a fresh Paper_Analysis_Inputs.xlsx.

The workbook holds every choice the paper analysis needs that is not in the
run folder: which futures are strategies, how cost and emissions are measured,
the robustness thresholds, the scenario-discovery settings, uncertainty labels
and which figures to make. run_paper_analysis.py reads it.

The values written here are EXAMPLES for the Bangladesh-India East training
run. Replace them with your own before using the results.

Spyder: press F5.   Prompt: python diagnosis_for_rdm/make_paper_inputs.py [--out FILE] [--overwrite]
"""

from __future__ import annotations

import argparse
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

HERE = Path(__file__).resolve().parent
DEFAULT_OUT = HERE / "Paper_Analysis_Inputs.xlsx"

HEAD = PatternFill("solid", fgColor="1F4E78")
INPUT = PatternFill("solid", fgColor="FFF2CC")
NOTE = Font(color="595959", italic=True)

README = [
    ("Paper analysis inputs — OSTRAM-RDM", "title"),
    ("", None),
    ("What this workbook is", "h"),
    ("Settings for run_paper_analysis.py, which turns a finished OSTRAM RDM run into the paper's tables and figures.", None),
    ("The run folder supplies the futures, sampled values and results (RDM_Experiment_Design.csv, RDM_Outputs.csv,", None),
    ("RDM_Run_Status.csv). This workbook supplies the judgements: which futures are strategies, how cost and emissions", None),
    ("are measured, and the thresholds that decide whether a future is acceptable.", None),
    ("", None),
    ("THE VALUES NOW IN THIS WORKBOOK ARE EXAMPLES (made up for the Bangladesh–India East training run). Replace them.", "warn"),
    ("", None),
    ("How to use it", "h"),
    ("1. Fill the yellow cells on each sheet. Do not rename sheets or column headers.", None),
    ("2. Run:  python diagnosis_for_rdm/run_paper_analysis.py --run <Run_Name>   (or set CONFIG and press F5 in Spyder).", None),
    ("3. Results go to <run>/diagnosis/paper/: Paper_Tables.xlsx, one CSV per table, figures/ and Key_Numbers.md.", None),
    ("", None),
    ("Two layers of analysis", "h"),
    ("The experiment is run once per OSTRAM pathway (runs for A_Calibrated_BAU, B_Optimised_VRE, C_Target_VRE) with the same futures and seed.", None),
    ("Layer 2 — interconnector timing within one pathway: what this script does. Run it once per run, e.g. --run bgd_indea_A, then _B, then _C.", None),
    ("Layer 1 — choosing between pathways A, B and C (nine pathway–timing combinations, compared across runs): run_layer1_analysis.py.", None),
    ("   The runs to compile are chosen in Layer1_Inputs.xlsx; this workbook supplies the Metrics, Thresholds, PRIM_Settings,", None),
    ("   Futures and Uncertainty_Labels for both layers. Results go to <workspace>/setups/<setup>/rdm/layer1_compiled/<name>/.", None),
    ("Keep Emissions_Budget_Method = Value, so that all three runs are judged against the same emissions budget.", None),
    ("", None),
    ("Sheets", "h"),
    ("Setup               Run to analyse, output folder, figure format, units shown, the reference future for paired differences.", None),
    ("Futures             One row per named future: label for tables and figures, Role, colour, marker, order.", None),
    ("                    Role = Strategy  — a decision being compared; regret and the acceptability test apply.", None),
    ("                    Role = Stress    — a storyline that changes conditions, not the decision (e.g. Tight region);", None),
    ("                                       reported and tested against the emissions budget only.", None),
    ("                    Role = Exclude   — left out of every table and figure.", None),
    ("Metrics             How the two performance metrics are computed from RDM_Outputs.csv: variable, filter, years, scale, unit.", None),
    ("Thresholds          θC (cost-regret threshold, %), the emissions budget BE and how it is set, and the sensitivity grid.", None),
    ("Scenario_Discovery  Which strategy and failure criterion to analyse with PRIM, and which two uncertainties to plot.", None),
    ("PRIM_Settings       Peeling alpha, minimum box mass, density threshold, maximum restricted uncertainties.", None),
    ("Uncertainty_Labels  Short names for X1, X2 ... used in tables and axis labels (falls back to the run's interface.xlsx).", None),
    ("Figures             Which figures to make, their file names and options (e.g. the interconnector technology for Figure S1).", None),
    ("", None),
    ("Definitions used by the scripts", "h"),
    ("Cost C(f,s)          sum of the Cost variable over its years, times Scale (default TotalDiscountedCost, M$ → bn USD).", None),
    ("Emissions E(f,s)     sum of the Emissions variable over its years, times Scale (default AnnualEmissions, all EMISSION codes).", None),
    ("Cost regret          100 × (C(f,s) − min over strategies C(·,s)) / min C(·,s), within the same sample s.", None),
    ("Acceptable           cost regret ≤ θC and E ≤ BE (Stress futures: E ≤ BE only).", None),
    ("Robustness score     share of a named future's sampled futures that are acceptable.", None),
    ("Vulnerable           not acceptable under the chosen criterion (Union = cost or emissions; Cost; Emissions).", None),
    ("PRIM box             coverage = vulnerable in box / all vulnerable;  density = vulnerable in box / all in box.", None),
    ("", None),
    ("Choosing the thresholds (see Supplementary Section S3)", "h"),
    ("θC: the premium decision makers would accept for a strategy that turns out not to be the cheapest; 1–5% is common.", None),
    ("BE, in order of preference: Value = a published NDC-consistent budget for both nodes;", None),
    ("    Central_of = cumulative emissions of a reference future's central run (e.g. F00 on root C_Target_VRE);", None),
    ("    Percentile_of = a percentile of a reference future's sampled emissions.", None),
    ("Always report Table S2 (sensitivity): if the ranking of strategies holds across the grid, the choice of threshold does not drive the result.", None),
]


def _header(ws, cols, widths):
    ws.append(cols)
    for i, w in enumerate(widths, start=1):
        c = ws.cell(1, i)
        c.fill, c.font = HEAD, Font(color="FFFFFF", bold=True)
        ws.column_dimensions[c.column_letter].width = w
    ws.freeze_panes = "A2"


def _rows(ws, rows, input_cols):
    for r in rows:
        ws.append(list(r))
        for j in input_cols:
            ws.cell(ws.max_row, j).fill = INPUT
        for c in ws[ws.max_row]:
            c.alignment = Alignment(vertical="top", wrap_text=True)


def _dropdown(ws, cells, options):
    """cells: a column letter (rows 2-200) or an explicit range such as 'B3'."""
    dv = DataValidation(type="list", formula1='"' + ",".join(options) + '"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(cells if any(ch.isdigit() for ch in cells) else f"{cells}2:{cells}200")


def build(out: Path) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "README"
    ws.column_dimensions["A"].width = 140
    for text, kind in README:
        ws.append([text])
        c = ws.cell(ws.max_row, 1)
        if kind == "title":
            c.font = Font(size=14, bold=True)
        elif kind == "h":
            c.font = Font(bold=True, color="1F4E78")
        elif kind == "warn":
            c.font = Font(bold=True, color="C00000")

    ws = wb.create_sheet("Setup")
    _header(ws, ["Setting", "Value", "Meaning"], [26, 34, 90])
    _rows(ws, [
        ("Run", "demo_C", "Run folder name under <workspace>/(setups/<setup>/)rdm/. Overridden by --run."),
        ("Setup", "unescap_training", "Only needed if two setups have a run of this name."),
        ("Workspace", "", "Blank = OSTRAM_WORKSPACE if set, else <clone>/workspace."),
        ("Run_Dir", "", "Or the full path of a run folder (overrides Run / Setup / Workspace)."),
        ("Output_Subfolder", "paper", "Results go to <run>/diagnosis/<this>/."),
        ("Reference_Future", "F00", "Named future the others are compared with, sample by sample (cost of delay)."),
        ("Figure_Formats", "png,pdf", "Comma-separated: png, pdf, svg, tiff. Journals usually want pdf or tiff."),
        ("Figure_DPI", 300, "Resolution of raster figures."),
        ("Cost_Decimals", 0, "Decimals for costs in tables."),
        ("Emissions_Decimals", 0, "Decimals for emissions in tables."),
    ], [2])

    ws = wb.create_sheet("Futures")
    _header(ws, ["Future_ID", "Label", "Role", "Colour", "Marker", "Order", "Note"], [11, 26, 12, 10, 8, 7, 70])
    _rows(ws, [
        ("F00", "F00 Baseline", "Strategy", "#257de0", "o", 1, "Pipeline on schedule."),
        ("F01", "F01 Delay to 2031", "Strategy", "#f47230", "s", 2, "No new interconnector capacity 2027–2030."),
        ("F02", "F02 Delay to 2035", "Strategy", "#00b894", "^", 3, "No new interconnector capacity 2027–2034."),
        ("F03", "F03 Tight region", "Stress", "#f2a600", "D", 4,
         "Changes conditions, not the decision: tested against the emissions budget only."),
    ], [2, 3, 4, 5, 6])
    _dropdown(ws, "C", ["Strategy", "Stress", "Exclude"])
    _dropdown(ws, "E", ["o", "s", "^", "D", "v", "P", "X"])

    ws = wb.create_sheet("Metrics")
    _header(ws, ["Metric", "Variable", "Filter_Column", "Filter_Values", "Year_From", "Year_To", "Scale",
                 "Unit_Label", "Note"], [11, 22, 14, 18, 10, 9, 9, 12, 70])
    _rows(ws, [
        ("Cost", "TotalDiscountedCost", "", "", 2023, 2050, 0.001, "bn USD",
         "OSTRAM reports M$; 0.001 converts to billion USD. Discounted to the first model year."),
        ("Emissions", "AnnualEmissions", "EMISSION", "", 2023, 2050, 1, "Mt CO₂",
         "Filter_Values blank = every EMISSION code (both nodes). E.g. CO2BGD for Bangladesh only."),
    ], [2, 3, 4, 5, 6, 7, 8])

    ws = wb.create_sheet("Thresholds")
    _header(ws, ["Setting", "Value", "Meaning"], [36, 18, 90])
    _rows(ws, [
        ("Cost_Regret_Threshold_pct", 3, "θC. A strategy fails the cost test when its cost regret exceeds this (%)."),
        ("Emissions_Budget_Method", "Value", "Value | Central_of | Percentile_of (see README). Use Value when comparing pathway runs A, B, C: the other methods give each run its own budget."),
        ("Emissions_Budget_Value", 1532, "BE in the Emissions unit, used when the method is Value. EXAMPLE NUMBER."),
        ("Emissions_Budget_Reference_Future", "F00", "Named future used by Central_of and Percentile_of."),
        ("Emissions_Budget_Percentile", 90, "Percentile used by Percentile_of."),
        ("Sensitivity_Cost_Regret_pct", "1,3,5", "θC values for Table S2."),
        ("Sensitivity_Budget_Shift_pct", "-10,0,10", "BE shifted by these percentages for Table S2."),
    ], [2])
    _dropdown(ws, "B3", ["Value", "Central_of", "Percentile_of"])

    ws = wb.create_sheet("Scenario_Discovery")
    _header(ws, ["Target_Future", "Criterion", "Run", "Make_Figure", "Plot_X", "Plot_Y", "Note"],
            [14, 11, 6, 12, 8, 8, 70])
    _rows(ws, [
        ("F02", "Union", "Y", "Y", "", "", "Main-text Figure 4 and Table 4 row 1. Plot_X/Plot_Y blank = the two uncertainties the box restricts."),
        ("F02", "Cost", "Y", "N", "", "", "Table 4 row 2."),
        ("F02", "Emissions", "Y", "N", "", "", "Table 4 row 3."),
        ("F01", "Union", "Y", "N", "", "", "Optional; for the Supplementary Information."),
    ], [1, 2, 3, 4, 5, 6])
    _dropdown(ws, "B", ["Union", "Cost", "Emissions"])
    _dropdown(ws, "C", ["Y", "N"])
    _dropdown(ws, "D", ["Y", "N"])

    ws = wb.create_sheet("PRIM_Settings")
    _header(ws, ["Setting", "Value", "Meaning"], [24, 10, 90])
    _rows(ws, [
        ("Peel_Alpha", 0.05, "Share of the remaining futures removed at each peeling step."),
        ("Min_Mass", 0.05, "Stop peeling when the box holds fewer than this share of futures."),
        ("Density_Threshold", 0.8, "Choose the highest-coverage box whose density is at least this."),
        ("Max_Restricted_Dims", 2, "At most this many uncertainties restricted in the chosen box (blank = no limit)."),
    ], [2])

    ws = wb.create_sheet("Uncertainty_Labels")
    _header(ws, ["X_Num", "Label"], [8, 40])
    _rows(ws, [("X1", "Bangladesh demand"), ("X2", "India East demand"), ("X3", "Gas price"),
               ("X4", "Coal price"), ("X5", "Solar capex"), ("X6", "Wind capex"),
               ("X7", "Battery capex"), ("X8", "Interconnector capex")], [2])

    ws = wb.create_sheet("Figures")
    _header(ws, ["Figure_ID", "Make", "File_Name", "Option", "Caption"], [10, 7, 24, 18, 110])
    _rows(ws, [
        ("Fig2", "Y", "Fig2_spread", "", "Cost and cumulative emissions across sampled futures, by named future."),
        ("Fig3", "Y", "Fig3_tradeoff", "", "Cost versus cumulative emissions, one point per future."),
        ("Fig4", "Y", "Fig4_discovery", "", "Scenario discovery: vulnerable futures and PRIM box (rows with Make_Figure = Y)."),
        ("FigS1", "Y", "FigS1_interconnector", "TRNBGDXXINDEA", "Interconnector capacity by named future (Option = technology)."),
        ("FigS2", "Y", "FigS2_drivers", "", "Association of each uncertainty with cost regret of the first discovery target."),
    ], [2, 3, 4])
    _dropdown(ws, "B", ["Y", "N"])

    wb.save(out)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--overwrite", action="store_true")
    a = ap.parse_args(argv)
    out = Path(a.out)
    if out.exists() and not a.overwrite:
        raise SystemExit(f"{out} exists; add --overwrite to replace it (your values would be lost).")
    print(f"Wrote {build(out)}")


if __name__ == "__main__":
    main()
