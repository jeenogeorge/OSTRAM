"""Check the paper analysis end to end on a small synthetic run.

Run from the clone root:  python -m unittest diagnosis_for_rdm/tests/test_paper.py
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import make_demo_run  # noqa: E402
import make_paper_inputs  # noqa: E402
from rdmdiag.paper import prim  # noqa: E402
from rdmdiag.paper.analysis import run  # noqa: E402
from rdmdiag.paper.inputs import check, read_inputs  # noqa: E402
from rdmdiag.paper.metrics import add_regret, future_metrics, read_outputs  # noqa: E402


class PaperAnalysisTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        cls.run_dir = make_demo_run.build(root / "setups" / "unescap_training" / "rdm" / "t_paper", 30, 7)
        cls.inputs = make_paper_inputs.build(root / "inputs.xlsx")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_inputs_are_valid(self):
        inp = read_inputs(self.inputs)
        check(inp)
        self.assertEqual(inp.strategies, ["F00", "F01", "F02"])

    def test_regret_is_zero_for_the_best_strategy(self):
        inp = read_inputs(self.inputs)
        fm = future_metrics(read_outputs(self.run_dir, inp), inp)
        fm = add_regret(fm, inp, 3.0, 1e9)
        strat = fm[fm.Named_Future.isin(inp.strategies) & fm.Comparable]
        mins = strat.groupby("Sample").Cost_Regret_pct.min()
        self.assertTrue(np.allclose(mins.values, 0.0))
        self.assertTrue(fm[fm.Named_Future == "F03"].Cost_Regret_pct.isna().all())

    def test_prim_finds_a_planted_box(self):
        rng = np.random.default_rng(0)
        X = pd.DataFrame(rng.random((400, 4)), columns=["A", "B", "C", "D"])
        y = ((X.A > 0.6) & (X.C < 0.3)).astype(int).values
        box, _ = prim.search(X, y, 0.05, 0.03, 0.8, 2)
        self.assertEqual(sorted(box.restricted), ["A", "C"])
        self.assertGreater(box.coverage, 0.7)

    def test_full_run_writes_tables_and_figures(self):
        inp = read_inputs(self.inputs)
        inp.setup["Figure_Formats"] = "png"
        inp.setup["Figure_DPI"] = 60
        res = run(self.run_dir, inp, log=lambda *a: None)
        xl = pd.ExcelFile(res["tables"])
        for sheet in ("Table3_Robustness", "Table4_Scenario_Discovery", "TableS2_Threshold_Sens"):
            self.assertIn(sheet, xl.sheet_names)
        names = {p.name for p in res["figures"]}
        self.assertIn("Fig2_spread.png", names)
        self.assertIn("Fig3_tradeoff.png", names)
        self.assertTrue(res["key_numbers"].read_text(encoding="utf-8").startswith("# Key numbers"))


if __name__ == "__main__":
    unittest.main()
