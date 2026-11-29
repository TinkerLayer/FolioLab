"""Result disclosure (docs/RULES.md, rule 11): every value of the calculator's catalogue says how it came about."""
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
from rechner import bundle as B  # noqa: E402

XS, YS = ["0", "1", "2", "3", "4"], ["1.1", "2.9", "5.2", "6.8", "9.1"]
LINES = ["v/t", "k = 2*v", "k/2 -> km/h", "L = [1, 2, 4, 8]", "q = 2*L", "M = [[1, 2], [3, 4]]", "D = M*M", "x^2 = 4",
         "a + b = 3; a - b = 1", "r = 0..4", "s = r^2 + 1", "fit = linreg(XV, YV)", "XV = [1 m, 2 m, 3 m]",
         "YV = [2 s, 4 s, 7 s]", "g = 3 m + 20 cm", "RT = Rgas*298.15", "w = 5,0 ± 0,1 mm", "h = 2*w", "m1 = 2 kg",
         "z = 0..10 slider", "y2 = z^2", "f(u) = u^2", "f(3)", "integral(u^2, u, 0, 1)"]
REQ = {"values": [{"id": "v", "sym": "v", "kind": "velocity", "value": "72", "unit": "km/h", "scope": "all"},
                  {"id": "t", "sym": "t", "kind": "time", "value": "8", "unit": "s", "scope": "all"}],
       "envs": [{"id": "e1", "name": "A", "items": [{"id": f"c{i}", "type": "calc", "src": s} for i, s in enumerate(LINES)]
                 + [{"id": "k1", "type": "card", "eq": "kin_a_mean", "vars": {}}]}],
       "angle": "rad", "lang": "de", "matrices": {"A": [[1, 2], [3, 4]]},
       "console": [{"tex": "1 + 1", "result_tex": "2"}],
       "include_derived": True,
       "plots": [{"title": "T", "view": {"xmin": -3, "xmax": 5, "ymin": -1, "ymax": 12}, "env": "",
                  "rows": [{"id": "1", "src": "y = x^2 - 1"},
                           {"id": "c", "src": "c = 3*2"},
                           {"id": "sl", "src": "bb = 2"},
                           {"id": "t", "kind": "table", "table": {"cols": [{"name": "x1", "values": XS},
                                                                           {"name": "y1", "values": YS}]}},
                           {"id": "r", "src": "y1 ~ a x1 + b"},
                           {"id": "f1", "kind": "fit", "of": "t", "model": "lin"},
                           {"id": "f2", "kind": "fit", "of": "t", "model": "exp"}]},
                 {"title": "alt", "functions": [{"kind": "fx", "expr": "x^2"},
                                                {"kind": "points", "x": [1, 2, 3, 4], "y": [2.1, 3.9, 6.2, 7.8], "fit": "lin"}],
                  "view": {"xmin": -2, "xmax": 5, "ymin": -1, "ymax": 9}}]}


def catalogue(lang):
    d = B.build(copy.deepcopy(REQ), lang=lang)
    return next(i["values"] for i in d["items"] if i.get("kind") == "values")


def balanced(tex: str) -> bool:
    depth = 0
    for m in re.finditer(r"\\.|[{}]", tex):
        depth += {"{": 1, "}": -1}.get(m.group(), 0)
        if depth < 0:
            return False
    return depth == 0


class Disclosure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vals = {lang: catalogue(lang) for lang in ("de", "en")}
        cls.by = {lang: {v["key"]: v for v in vals} for lang, vals in cls.vals.items()}

    def test_no_gaps(self):
        for lang, vals in self.vals.items():
            with self.subTest(lang=lang):
                self.assertGreater(len(vals), 200)
                self.assertEqual(labbundle.disclosure_gaps(vals), {"no_values": [], "no_equation": []})

    def test_equations_are_one_line_of_math(self):
        for lang, vals in self.vals.items():
            for v in vals:
                for field in ("eq", "eqn"):
                    tex = v.get(field) or ""
                    with self.subTest(lang=lang, key=v["key"], field=field):
                        self.assertNotIn("\n", tex)
                        self.assertNotIn("$", tex)
                        self.assertTrue(balanced(tex), tex)
                with self.subTest(lang=lang, key=v["key"]):
                    self.assertNotIn(r"\begin{array}", v.get("eqn") or "")   # the window draws no array environment

    def test_the_numbers_are_put_in(self):
        de, en = self.by["de"], self.by["en"]
        self.assertEqual(de["zeile-k"]["eq"], r"k = 2\,v")
        self.assertEqual(de["zeile-k"]["eqn"], r"k = 2 \cdot 20\,\mathrm{m}/\mathrm{s} = 40\,\mathrm{m}/\mathrm{s}")
        self.assertIn(r"2 \cdot 0{,}005\,\mathrm{m} = 0{,}01", de["zeile-h"]["eqn"])
        self.assertIn(r"2 \cdot 0.005\,\mathrm{m} = 0.01", en["zeile-h"]["eqn"])
        self.assertIn(r"\frac{25{,}1}{5} = 5{,}02", de["d1-t-1-mittel"]["eqn"])
        self.assertIn("0{,}997305", de["d1-r-r2"]["eqn"])
        self.assertIn("0.997305", en["d1-r-r2"]["eqn"])

    def test_every_decimal_follows_the_language(self):
        for v in self.vals["en"]:
            self.assertNotIn("{,}", v.get("eqn") or "", v["key"])
        self.assertTrue(any("{,}" in (v.get("eqn") or "") for v in self.vals["de"]))

    def test_stated_values_are_inputs(self):
        for lang, by in self.by.items():
            for key in ("zeile-w", "zeile-L-1"):
                with self.subTest(lang=lang, key=key):
                    self.assertFalse(by[key].get("eq"))
                    self.assertEqual(by[key].get("kind"), "input")


if __name__ == "__main__":
    unittest.main()
