# -*- coding: utf-8 -*-
"""
make_layer1_inputs.py — write a fresh Layer1_Inputs.xlsx.

Layer1_Inputs.xlsx chooses which RDM runs (one per pathway) are compiled for
Layer 1, the choice between pathways. Metrics, thresholds, PRIM settings,
future roles and uncertainty labels come from Paper_Analysis_Inputs.xlsx, so
Layer 1 and Layer 2 use the same definitions.

The values written here are EXAMPLES. Replace the run names with yours.

Spyder: press F5.   Prompt: python diagnosis_for_rdm/make_layer1_inputs.py [--out FILE] [--overwrite]
"""

from __future__ import annotations

import argparse
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

from make_paper_inputs import _dropdown, _header, _rows

HERE = Path(__file__).resolve().parent
DEFAULT_OUT = HERE / "Layer1_Inputs.xlsx"

README = [
    ("Layer 1 inputs — choosing between pathways (OSTRAM-RDM)", "title"),
    ("", None),
    ("What Layer 1 does", "h"),
    ("Each run listed on the Runs sheet is the same RDM experiment (same futures, uncertainties, samples and seed) on a", None),
    ("different OSTRAM root, i.e. a different pathway. run_layer1_analysis.py compiles them and compares every", None),
    ("pathway–timing combination (A-F00 ... C-F02) sample by sample: regret against the best combination in each sample,", None),
    ("the acceptability test, a ranking, scenario discovery on the most robust combination, and the figures.", None),
    ("", None),
    ("THE RUN NAMES NOW IN THIS WORKBOOK ARE EXAMPLES (the synthetic demo runs). Replace them with yours.", "warn"),
    ("", None),
    ("How to use it", "h"),
    ("1. Runs sheet: one row per pathway run. Include = Y to compile it. Leave out support roots such as BAU.", None),
    ("2. Paper_Analysis_Inputs.xlsx supplies Metrics, Thresholds, PRIM_Settings, Futures (roles, timing labels, markers)", None),
    ("   and Uncertainty_Labels. Keep Emissions_Budget_Method = Value there so every pathway faces the same budget.", None),
    ("3. Run:  python diagnosis_for_rdm/run_layer1_analysis.py   (or set CONFIG and press F5 in Spyder).", None),
    ("4. Results go to <workspace>/setups/<setup>/rdm/layer1_compiled/<Comparison_Name>/, with a copy of both workbooks.", None),
    ("   That folder has no rdm_manifest.json, so OSTRAM and run_diagnosis.py never mistake it for a run.", None),
    ("", None),
    ("Rules the script applies", "h"),
    ("- The runs must hold the same futures and the same sampled values; the script checks this and stops if not.", None),
    ("- A sample is compared only when every strategy combination solved in it. Samples left out are listed in", None),
    ("  L1_Excluded_Samples with the futures that did not solve.", None),
    ("- Stress futures (Role = Stress, e.g. F03) are reported per pathway and tested against the emissions budget only.", None),
    ("- Ranking: share of futures acceptable, then the lowest maximum cost regret.", None),
    ("", None),
    ("Sheets", "h"),
    ("Setup               Comparison name, setup, workspace, output root, reference combination, figure format.", None),
    ("Runs                Run name, pathway code (A, B, C ... no '-'), label, colour, order, Include.", None),
    ("Scenario_Discovery  Target combination (Most_Robust = the top of the ranking, or e.g. C-F00), criterion, figure.", None),
]


def build(out: Path) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "README"
    ws.column_dimensions["A"].width = 130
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
        ("Comparison_Name", "bgd_indea_ABC", "Folder name for the compiled results."),
        ("Paper_Inputs", "", "Blank = Paper_Analysis_Inputs.xlsx next to the script; or a full path."),
        ("Setup", "unescap_training", "Setup the runs belong to."),
        ("Workspace", "", "Blank = OSTRAM_WORKSPACE if set, else <clone>/workspace."),
        ("Output_Root", "", "Blank = <workspace>/setups/<setup>/rdm/layer1_compiled/."),
        ("Reference_Combination", "A-F00", "Combination the others are compared with, sample by sample; also the reference "
                                            "for the emissions budget if its method is Central_of or Percentile_of."),
        ("Figure_Formats", "png,pdf", "Comma-separated: png, pdf, svg, tiff."),
        ("Figure_DPI", 300, "Resolution of raster figures."),
    ], [2])

    ws = wb.create_sheet("Runs")
    _header(ws, ["Include", "Run_Name", "Pathway_ID", "Pathway_Label", "Colour", "Order", "Note"],
            [8, 22, 11, 22, 10, 7, 70])
    _rows(ws, [
        ("Y", "demo_A", "A", "A Calibrated BAU", "#7a7a7a", 1, "Root A_Calibrated_BAU: the reference pathway."),
        ("Y", "demo_B", "B", "B Optimised VRE", "#257de0", 2, "Root B_Optimised_VRE."),
        ("Y", "demo_C", "C", "C NDC target", "#00b894", 3, "Root C_Target_VRE."),
        ("N", "demo_BAU", "BAU", "BAU (support root)", "#c9c9c9", 4, "Support root for A: leave out of the comparison."),
    ], [1, 2, 3, 4, 5, 6])
    _dropdown(ws, "A", ["Y", "N"])

    ws = wb.create_sheet("Scenario_Discovery")
    _header(ws, ["Target_Combination", "Criterion", "Run", "Make_Figure", "Plot_X", "Plot_Y", "Note"],
            [20, 11, 6, 12, 8, 8, 70])
    _rows(ws, [
        ("Most_Robust", "Union", "Y", "Y", "", "", "Top of the ranking; failing either test. Plot blank = the box's own uncertainties."),
        ("Most_Robust", "Cost", "Y", "N", "", "", ""),
        ("Most_Robust", "Emissions", "Y", "N", "", "", ""),
        ("C-F00", "Union", "N", "N", "", "", "Any combination can be named."),
    ], [1, 2, 3, 4, 5, 6])
    _dropdown(ws, "B", ["Union", "Cost", "Emissions"])
    _dropdown(ws, "C", ["Y", "N"])
    _dropdown(ws, "D", ["Y", "N"])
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
