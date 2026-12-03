# -*- coding: utf-8 -*-
"""
run_paper_analysis.py — the paper's tables and figures for one OSTRAM RDM run.

Reads a run folder (RDM_Experiment_Design.csv, RDM_Outputs.csv,
RDM_Run_Status.csv, rdm_manifest.json) and the settings in
Paper_Analysis_Inputs.xlsx, and writes to <run>/diagnosis/paper/:

  Paper_Tables.xlsx            every table on its own sheet (also one CSV per table):
    Table3_Robustness            cost and emissions spread, regret, % acceptable, per named future
    Table_Cost_of_Delay          each named future minus the reference, paired by sample
    Table4_Scenario_Discovery    PRIM box, coverage and density per target and criterion
    TableS1_Run_Settings         what was run and how it was judged
    TableS2_Threshold_Sens       % acceptable over a grid of thresholds
    TableS3_Run_Status           solved / unsolved futures (with leads from run_diagnosis.py)
    Future_Metrics               one row per future: cost, emissions, regret, pass/fail, sampled values
    PRIM_*                       the full peeling trajectory of each discovery run
  figures/                     Fig2_spread, Fig3_tradeoff, Fig4_discovery_*, FigS1_interconnector, FigS2_drivers
  Key_Numbers.md               the numbers the paper's text needs, as sentences

Like run_diagnosis.py it only reads the run; it never changes it and is not
part of python -m ostram.

Spyder: edit CONFIG and press F5.
Prompt: python diagnosis_for_rdm/run_paper_analysis.py --run demo_paper
        python diagnosis_for_rdm/run_paper_analysis.py --run-dir D:/OSTRAM/workspace/setups/unescap_training/rdm/bgd_indea_B
        python diagnosis_for_rdm/run_paper_analysis.py --inputs my_inputs.xlsx
Flags override CONFIG; CONFIG overrides the Setup sheet of the inputs workbook.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

# =============================================================================
# CONFIG  (None = take it from the Setup sheet of the inputs workbook)
# =============================================================================
CONFIG = {
    "inputs": None,      # None = Paper_Analysis_Inputs.xlsx next to this script
    "run": None,         # e.g. "bgd_indea_B"
    "setup": None,       # e.g. "unescap_training"
    "workspace": None,
    "run_dir": None,     # full path of a run folder; overrides run / setup / workspace
    "out_dir": None,     # None = <run>/diagnosis/<Output_Subfolder>/
}
# =============================================================================

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))


def _blank(v):
    return v is None or str(v).strip() in ("", "nan", "None")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--inputs", default=CONFIG["inputs"])
    ap.add_argument("--run", default=CONFIG["run"])
    ap.add_argument("--setup", default=CONFIG["setup"])
    ap.add_argument("--workspace", default=CONFIG["workspace"])
    ap.add_argument("--run-dir", default=CONFIG["run_dir"])
    ap.add_argument("--out-dir", default=CONFIG["out_dir"])
    a = ap.parse_args(argv)

    from rdmdiag.paper.analysis import run
    from rdmdiag.paper.inputs import check, read_inputs
    from rdmdiag.run import resolve_run

    inputs_path = Path(a.inputs) if a.inputs else HERE / "Paper_Analysis_Inputs.xlsx"
    inp = read_inputs(inputs_path)
    check(inp)
    s = inp.setup
    run_dir = a.run_dir or (None if _blank(s.get("Run_Dir")) else s.get("Run_Dir"))
    ref = resolve_run(run=a.run or (None if _blank(s.get("Run")) else str(s.get("Run"))),
                      setup=a.setup or (None if _blank(s.get("Setup")) else str(s.get("Setup"))),
                      run_dir=run_dir,
                      workspace=a.workspace or (None if _blank(s.get("Workspace")) else s.get("Workspace")))
    print(f"\nPaper analysis — run {ref.label}\n  run folder: {ref.path}\n  inputs:     {inputs_path}")
    t0 = time.time()
    res = run(ref.path, inp, a.out_dir)
    print(f"\nDone in {time.time() - t0:.1f} s.\n  tables:  {res['tables']}\n  numbers: {res['key_numbers']}")
    for p in res["figures"]:
        print(f"  figure:  {p}")


if __name__ == "__main__":
    main()
