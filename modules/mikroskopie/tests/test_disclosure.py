"""Result disclosure (docs/RULES.md, rule 11): every value of the report says how it came about."""
import copy
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

import labbundle  # noqa: E402

from mikro import bundle  # noqa: E402
from mikro.analysis import run  # noqa: E402
from mikro.imageio import load_bytes, sample_image  # noqa: E402

PIPE = [{"op": "background", "radius": 30}, {"op": "gauss", "sigma": 1.5},
        {"op": "threshold", "method": "otsu", "dark": True}, {"op": "fill"}]
UNC = {"method": "gum", "p": 0.95, "k": None, "cal": {"mode": "line", "L": 50.0, "N": 200.0}, "boot": 50,
       "specs": {"cal_len": {"parts": [{"kind": "u", "u": 0.1}]}, "cal_px": {"parts": [{"kind": "u", "u": 0.5}]}}}
STATE = {"pipeline": PIPE, "particles": {"size_min": 2}, "calib": {"pw": 0.25, "ph": 0.25, "unit": "µm"},
         "grain": {"boundary": "bg"},
         "phases": {"classes": [{"name": "A", "lo": 0, "hi": 200}, {"name": "B", "lo": 201, "hi": 70000}],
                    "grid": {"rows": 10, "cols": 10}},
         "rois": [{"type": "rect", "x": 50, "y": 60, "w": 200, "h": 150, "name": "Feld A"},
                  {"type": "oval", "x": 300, "y": 60, "w": 100, "h": 80, "name": "O"},
                  {"type": "polygon", "pts": [[10, 10], [60, 15], [40, 70]], "name": "Poly"},
                  {"type": "line", "x1": 100, "y1": 300, "x2": 600, "y2": 320, "name": "L1"},
                  {"type": "point", "pts": [[20, 20]], "name": "P"}],
         "compare": {"name": "Laser", "key": "d", "share": "x", "version": 1, "title": "T",
                     "values_m": [float(x) * 1e-6 for x in (2, 3, 4, 5, 6, 7, 8, 9)]},
         "equations": [{"sym": "ratio", "expr": "D90/D10", "digits": 4, "unit": "", "label": "r"}],
         "unc": UNC}


def value_list(b):
    return next(i["values"] for i in b["items"] if i.get("kind") == "values")


class Disclosure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.name = sample_image()
        cls.st = load_bytes(cls.raw, cls.name)
        cls.one = {lang: value_list(bundle.build([(cls.st, cls.raw, copy.deepcopy(STATE))], {"items": []}, lang))
                   for lang in ("de", "en")}
        other = copy.deepcopy(STATE)
        other.update({"calib": {"pw": 400.0, "ph": 400.0, "unit": "nm"}, "unc": {**UNC, "cal": {"mode": "px"}}, "particles": {"size_min": 1}})
        st2 = load_bytes(cls.raw, "zweites.tif")
        cls.two = value_list(bundle.build([(cls.st, cls.raw, copy.deepcopy(STATE)), (st2, cls.raw, other)], {"items": []}, "de"))
        cls.a = run(cls.st, copy.deepcopy(STATE), "de")
        cls.v = {v["key"]: v for v in cls.one["de"]}

    def test_no_gaps(self):
        for name, vals in (("de", self.one["de"]), ("en", self.one["en"]), ("two images", self.two)):
            gaps = labbundle.disclosure_gaps(vals)
            self.assertEqual(gaps["no_values"], [], name)
            self.assertEqual(gaps["no_equation"], [], name)

    def test_equations_are_one_line(self):
        for vals in (self.one["de"], self.one["en"], self.two):
            for v in vals:
                for f in ("eq", "eqn"):
                    t = v.get(f) or ""
                    self.assertNotIn("$", t, v["key"])
                    self.assertNotIn("\n", t, v["key"])
                    self.assertIsNone(re.search(r"(?<!\\)%", t), (v["key"], t))
                    self.assertEqual(t.count("{") - t.count(r"\{"), t.count("}") - t.count(r"\}"), (v["key"], t))
                    self.assertIsNone(re.search(r"None|nan", t), (v["key"], t))

    def test_decimal_mark_of_the_language(self):
        for v in self.one["de"]:
            self.assertIsNone(re.search(r"\d\.\d", v.get("eqn") or ""), (v["key"], v.get("eqn")))
        for v in self.one["en"]:
            self.assertNotIn("{,}", v.get("eqn") or "", v["key"])

    def test_numbers_are_the_ones_used(self):
        st = self.a.proc.stack
        self.assertEqual(self.v["imgW"]["eqn"], f"W = {st.width} \\cdot 0{{,}}25000 = " + f"{st.width * 0.25:.1f}".replace(".", "{,}"))
        r = self.a.phases["rows"][0]
        eqn = self.v["phase1Frac"]["eqn"]
        self.assertIn(rf"\frac{{{r['pixels']}}}{{{self.a.phases['pixels']}}}", eqn)
        self.assertTrue(eqn.endswith(f"{r['fraction']:.2f}".replace(".", "{,}") + r"\,\%"), eqn)
        it = self.a.grain["intercept"]
        self.assertTrue(self.v["grainP"]["eqn"].endswith(f"= {it['P']}"))
        m = self.a.measurements[0]
        self.assertIn(f"A = {m['Pixels']} ", self.v["roi1Area"]["eqn"])
        self.assertIn(r"\frac{L}{N}", self.v["px"]["eq"])
        self.assertTrue(self.v["px"]["eqn"].startswith(r"p = \frac{50"), self.v["px"]["eqn"])
        self.assertTrue(self.v["meanECD"]["eqn"].endswith(f"{self.a.part['summary']['MeanECD']:.3f}".replace(".", "{,}")), self.v["meanECD"]["eqn"])

    def test_not_calculated_says_what_it_is(self):
        self.assertEqual(self.v["n"]["kind"], "count")
        self.assertEqual(self.v["phase1Lo"]["kind"], "input")
        self.assertEqual(self.v["roi4Start"]["kind"], "measured")


if __name__ == "__main__":
    unittest.main()
