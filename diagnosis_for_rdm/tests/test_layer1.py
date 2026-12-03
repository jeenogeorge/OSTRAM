"""Check Layer 1 (compiling pathway runs) on three small synthetic runs.

Run from the clone root:  python -m unittest diagnosis_for_rdm/tests/test_layer1.py
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import make_demo_run  # noqa: E402
import make_layer1_inputs  # noqa: E402
import make_paper_inputs  # noqa: E402
from rdmdiag.paper.inputs import read_inputs  # noqa: E402
from rdmdiag.paper.layer1 import read_layer1_inputs, run_layer1  # noqa: E402
from rdmdiag.run import RunRef  # noqa: E402


class Layer1Test(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.runs = {p: make_demo_run.build(self.root / f"demo_{p}", 24, 3, p) for p in "ABC"}
        self.l1 = read_layer1_inputs(make_layer1_inputs.build(self.root / "l1.xlsx"))
        self.inp = read_inputs(make_paper_inputs.build(self.root / "p.xlsx"))
        self.l1.setup.update({"Figure_Formats": "png", "Figure_DPI": 60})

    def tearDown(self):
        self.tmp.cleanup()

    def resolve(self, name):
        return RunRef(name, "", self.root / name)

    def test_compiles_three_pathways(self):
        res = run_layer1(self.l1, self.inp, self.resolve, self.root / "out", log=lambda *a: None)
        t3 = pd.read_excel(res["tables"], sheet_name="Table3_L1_Robustness")
        self.assertEqual(len(t3), 12)                      # 3 pathways x (3 strategies + 1 stress)
        fm = pd.read_csv(res["out_dir"] / "L1_Future_Metrics.csv")
        comp = fm[fm.Comparable.astype(bool) & (fm.Sample > 0)]
        self.assertTrue((comp.groupby("Sample").Cost_Regret_pct.min().abs() < 1e-9).all())
        excl = pd.read_csv(res["out_dir"] / "L1_Excluded_Samples.csv")
        self.assertTrue(set(excl.Sample).isdisjoint(set(comp.Sample)))
        self.assertTrue((res["out_dir"] / "Layer1_Inputs_used.xlsx").is_file())

    def test_stops_when_samples_differ(self):
        make_demo_run.build(self.root / "demo_C", 24, 99, "C")   # different seed
        with self.assertRaises(SystemExit):
            run_layer1(self.l1, self.inp, self.resolve, self.root / "out", log=lambda *a: None)


if __name__ == "__main__":
    unittest.main()
