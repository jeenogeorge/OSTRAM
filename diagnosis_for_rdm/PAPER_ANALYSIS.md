# Paper analysis for OSTRAM RDM runs

Three scripts and one workbook turn a finished RDM run into the tables and
figures of the OSTRAM-RDM application paper. Like the rest of
`diagnosis_for_rdm`, they only read a run folder and write into its
`diagnosis/` subfolder; nothing here is part of `python -m ostram`.

| File | What it does |
|---|---|
| `Paper_Analysis_Inputs.xlsx` | Your choices: strategies vs stress futures, how cost and emissions are measured, θC and the emissions budget, PRIM settings, labels, figures. Has its own README sheet. **The values in it now are examples.** |
| `run_paper_analysis.py` | Reads the run and the workbook, writes tables, figures and `Key_Numbers.md` to `<run>/diagnosis/paper/`. |
| `make_paper_inputs.py` | Writes a fresh copy of the workbook (with `--overwrite` it replaces yours). |
| `Layer1_Inputs.xlsx` | Layer 1: which runs (one per pathway) to compile, output name, scenario-discovery targets. README sheet inside. |
| `run_layer1_analysis.py` | Layer 1: compiles the runs and writes the pathway-choice tables and figures. |
| `make_layer1_inputs.py` | Writes a fresh `Layer1_Inputs.xlsx`. |
| `make_demo_run.py` | Writes **synthetic** runs `demo_A`, `demo_B`, `demo_C` (same draws, made-up pathway effects) to try the scripts. |
| `rdmdiag/paper/` | The code: `inputs`, `metrics`, `prim`, `tables`, `figures`, `analysis`. |
| `tests/test_paper.py`, `tests/test_layer1.py` | End-to-end checks on small synthetic runs. |

## Two layers

The RDM experiment is run once per OSTRAM pathway (A_Calibrated_BAU, B_Optimised_VRE,
C_Target_VRE) with the same futures, uncertainties and seed.

* **Layer 2 — interconnector timing within one pathway.** What these scripts do: run
  `run_paper_analysis.py` once per run (`--run bgd_indea_A`, `_B`, `_C`); each gets its own
  `diagnosis/paper/` folder. Order does not matter.
* **Layer 1 — choosing between pathways.** All nine pathway–timing combinations compared
  sample by sample across the three runs: `run_layer1_analysis.py`, with the runs chosen in
  `Layer1_Inputs.xlsx` (leave support roots such as BAU out). It stops if the runs' sampled values
  differ. Results go to `<workspace>/setups/<setup>/rdm/layer1_compiled/<Comparison_Name>/`
  (no `rdm_manifest.json` there, so it is never mistaken for a run), with a copy of both workbooks.
  A sample is compared only if every combination solved in it; the rest are listed in
  `L1_Excluded_Samples`. Layer 1 and Layer 2 are independent: either can be run first.

Use `Emissions_Budget_Method = Value` so the three runs are judged against the same budget.

## Quick start

From the clone root, in the OSTRAM conda environment:

```bat
:: 1. Try it on made-up data
python diagnosis_for_rdm\make_demo_run.py --samples 100
python diagnosis_for_rdm\run_paper_analysis.py --run demo_C
python diagnosis_for_rdm\run_layer1_analysis.py

:: 2. On a real run: fill Paper_Analysis_Inputs.xlsx, then
python diagnosis_for_rdm\run_paper_analysis.py --run bgd_indea_B --setup unescap_training
```

Spyder: open `run_paper_analysis.py`, set `CONFIG`, press F5. Flags override
`CONFIG`; `CONFIG` overrides the workbook's Setup sheet.

Needs only pandas, numpy, matplotlib and openpyxl (already in the OSTRAM
environment). Run `run_diagnosis.py` first if you want the unsolved futures'
leading levers in Table S3.

## What the run must contain

`RDM_Experiment_Design.csv`, `RDM_Outputs.csv`, `RDM_Run_Status.csv` and
`rdm_manifest.json`, as written by `rdm run` / `rdm collect`.
`RDM_Outputs.csv` must hold the Metrics variables (default
`TotalDiscountedCost` and `AnnualEmissions`) and, for Figure S1,
`TotalCapacityAnnual`: tick them `Export = Y` on the interface's Outputs sheet.

## What it writes (`<run>/diagnosis/paper/`)

| Output | Paper |
|---|---|
| `Table3_Robustness` | Table 3: cost and emissions median (p10–p90), central future, median and max cost regret, % acceptable |
| `Table_Cost_of_Delay` | Text of Section 3.2: each named future minus the reference, paired by sample |
| `Table4_Scenario_Discovery` | Table 4: PRIM box, futures in box, coverage, density |
| `TableS1_Run_Settings` | Table S1 |
| `TableS2_Threshold_Sens` | Table S2: % acceptable over the θC × BE grid |
| `TableS3_Run_Status` | Table S3 |
| `Future_Metrics` | One row per future: cost, emissions (total and by country), regret, pass/fail, sampled values |
| `PRIM_*` | Peeling trajectory of the chosen box (coverage–density trade-off) |
| `figures/Fig2_spread` | Figure 2 |
| `figures/Fig3_tradeoff` | Figure 3 (open black markers = central futures) |
| `figures/Fig4_discovery_<future>_<criterion>` | Figure 4 |
| `figures/FigS1_interconnector`, `FigS2_drivers` | Figures S1, S2 |
| `Key_Numbers.md` | The numbers for the text, as sentences |

Everything is in `Paper_Tables.xlsx` (one sheet per table) and also as one CSV per table.

## Method, in brief

* **Metrics.** Cost = Cost variable summed over its years × Scale; Emissions likewise. Emissions are also split by country from the `EMISSION` code (`CO2BGD` → BGD).
* **Regret** is computed among `Strategy` futures within each sample, and only in samples where every strategy solved (`Comparable`), so one unsolved future never makes another look worse.
* **Acceptable** = cost regret ≤ θC and emissions ≤ BE. `Stress` futures (e.g. F03 Tight region) are tested against BE only.
* **PRIM** peels at rate `Peel_Alpha` down to `Min_Mass`. With `Max_Restricted_Dims` = k it searches every subset of at most k uncertainties and keeps the box with the highest coverage at `Density_Threshold`, which gives boxes a reader can interpret. Leave it blank for classic all-dimension peeling. For pasting and significance tests, EMA Workbench's `prim` gives comparable boxes.
* **Drivers (Figure S2)** are absolute Spearman rank correlations with the first discovery target's cost regret — a quick screen; replace with a global sensitivity measure for the final paper if reviewers ask.
