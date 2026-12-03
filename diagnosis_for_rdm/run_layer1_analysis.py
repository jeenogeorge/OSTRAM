# -*- coding: utf-8 -*-
"""
run_layer1_analysis.py — Layer 1: compile several pathway runs and choose between pathways.

Reads the runs listed in Layer1_Inputs.xlsx (one RDM run per OSTRAM root, same
futures and seed) and the definitions in Paper_Analysis_Inputs.xlsx, and writes
to <workspace>/setups/<setup>/rdm/layer1_compiled/<Comparison_Name>/:

  Layer1_Tables.xlsx  (also one CSV per table)
    Table3_L1_Robustness        every pathway–timing combination: cost, emissions, regret, % acceptable
    L1_Ranking                  combinations ranked by % acceptable, then maximum cost regret
    L1_Differences              each combination minus the reference, paired by sample
    TableS7_L1_Discovery        PRIM boxes for the most robust combination
    TableS2_L1_Threshold_Sens   % acceptable over the θC × BE grid
    L1_Excluded_Samples         samples left out because a combination did not solve, and which
    L1_Run_Status               solved / not solved per run and combination
    L1_Future_Metrics           one row per future of every run
  figures/  Fig2a_L1_tradeoff, Fig2b_L1_acceptable, FigL1_discovery_*
  Key_Numbers_Layer1.md, and copies of both input workbooks

It only reads the runs; it never changes them and is not part of python -m ostram.
Run run_paper_analysis.py on each run for Layer 2; the two are independent.

Spyder: edit CONFIG and press F5.
Prompt: python diagnosis_for_rdm/run_layer1_analysis.py
        python diagnosis_for_rdm/run_layer1_analysis.py --inputs my_layer1.xlsx
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

# =============================================================================
CONFIG = {
    "inputs": None,        # None = Layer1_Inputs.xlsx next to this script
    "paper_inputs": None,  # None = Setup > Paper_Inputs, else Paper_Analysis_Inputs.xlsx next to this script
    "out_root": None,      # None = Setup > Output_Root, else <workspace>/setups/<setup>/rdm/layer1_compiled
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
    ap.add_argument("--paper-inputs", default=CONFIG["paper_inputs"])
    ap.add_argument("--out-root", default=CONFIG["out_root"])
    a = ap.parse_args(argv)

    from rdmdiag.paper.inputs import check, read_inputs
    from rdmdiag.paper.layer1 import read_layer1_inputs, run_layer1
    from rdmdiag.run import default_workspace, resolve_run

    l1 = read_layer1_inputs(Path(a.inputs) if a.inputs else HERE / "Layer1_Inputs.xlsx")
    if l1.problems:
        raise SystemExit(f"Problems in {l1.path.name}:\n  - " + "\n  - ".join(l1.problems))
    s = l1.setup
    paper = a.paper_inputs or (None if _blank(s.get("Paper_Inputs")) else s.get("Paper_Inputs"))
    inp = read_inputs(Path(paper) if paper else HERE / "Paper_Analysis_Inputs.xlsx")
    check(inp)

    setup = None if _blank(s.get("Setup")) else str(s.get("Setup")).strip()
    workspace = None if _blank(s.get("Workspace")) else Path(str(s.get("Workspace")))
    out_root = a.out_root or (None if _blank(s.get("Output_Root")) else s.get("Output_Root"))
    if out_root:
        out_root = Path(out_root)
    else:
        ws = workspace or default_workspace()
        out_root = (ws / "setups" / setup / "rdm" / "layer1_compiled") if setup else (ws / "rdm" / "layer1_compiled")

    def resolve(run_name):
        return resolve_run(run=run_name, setup=setup, workspace=workspace)

    print(f"\nLayer 1 — {s.get('Comparison_Name')}\n  inputs: {l1.path}\n  paper inputs: {inp.path}")
    t0 = time.time()
    res = run_layer1(l1, inp, resolve, out_root)
    print(f"\nDone in {time.time() - t0:.1f} s. Most robust: {res['best']}\n  tables:  {res['tables']}\n"
          f"  numbers: {res['key_numbers']}")
    for p in res["figures"]:
        print(f"  figure:  {p}")


if __name__ == "__main__":
    main()
