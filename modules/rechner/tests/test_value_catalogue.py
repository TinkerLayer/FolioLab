"""Report values of the calculator: what the figures and panels show is available as a value, with group and equation."""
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

from rechner import bundle as B  # noqa: E402
from rechner import catalogue as CT  # noqa: E402
from rechner import graph as G  # noqa: E402

XS, YS = ["0", "1", "2", "3"], ["8", "6", "3", "1"]
REQ = {"values": [{"id": "v", "sym": "v", "kind": "velocity", "value": "72", "unit": "km/h", "scope": "all"},
                  {"id": "t", "sym": "t", "kind": "time", "value": "8", "unit": "s", "scope": "all"}],
       "envs": [{"id": "e1", "name": "A", "items": [
           {"id": "c1", "type": "calc", "src": "v/t"},
           {"id": "c2", "type": "calc", "src": "k = 2*v"},
           {"id": "c4", "type": "calc", "src": "L = [1, 2, 4, 8]"},
           {"id": "c5", "type": "calc", "src": "q = 2*L"},
           {"id": "c8", "type": "calc", "src": "x^2 = 4"},
           {"id": "c20", "type": "calc", "src": "w = 5,0 ± 0,1 mm"},
           {"id": "c21", "type": "calc", "src": "h = 2*w"},
           {"id": "k1", "type": "card", "eq": "kin_a_mean", "vars": {}}]}],
       "angle": "rad", "lang": "de", "matrices": {"A": [[1, 2], [3, 4]]},
       "plots": [{"title": "T", "view": {"xmin": -3, "xmax": 3, "ymin": -1, "ymax": 9}, "env": "",
                  "rows": [{"id": "1", "src": "y = x^2 - 1"},
                           {"id": "c", "src": "c = 3*2"},
                           {"id": "t", "kind": "table", "table": {"cols": [{"name": "x1", "values": XS},
                                                                           {"name": "y1", "values": YS}]}},
                           {"id": "r", "src": "y1 ~ a x1 + b"}]}]}


def values(lang="de", req=REQ):
    d = B.build(copy.deepcopy(req), lang=lang)
    return next(i["values"] for i in d["items"] if i.get("kind") == "values"), d


class Catalogue(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vals, cls.bundle = values()
        cls.by = {v["key"]: v for v in cls.vals}

    def test_keys_valid_and_unique(self):
        keys = [v["key"] for v in self.vals]
        self.assertEqual(len(keys), len(set(keys)))
        for k in keys:
            self.assertRegex(k, r"^[A-Za-z0-9-]+$")
            self.assertFalse(k.lower().endswith(("-eq", "-eqn")), k)

    def test_every_value_has_a_group(self):
        self.assertEqual([v["key"] for v in self.vals if not v.get("group")], [])

    def test_no_warnings(self):
        self.assertFalse(self.bundle.get("warnings"))

    def test_key_rows_of_the_regression_are_values(self):
        plot = REQ["plots"][0]
        res, _ = G.evaluate(plot, {"vars": {}, "angle": "rad"}, "de", {})
        o = res["r"]
        for p, v in o["params"].items():
            self.assertAlmostEqual(self.by[f"d1-r-{p}"]["num"], v, places=9)
            self.assertAlmostEqual(self.by[f"d1-r-{p}-u"]["num"], o["u"][p], places=9)
            self.assertAlmostEqual(self.by[f"d1-r-{p}-ci"]["num"], o["ci"][p], places=9)
            self.assertIn(r"\min", self.by[f"d1-r-{p}"]["eq"])
        self.assertAlmostEqual(self.by["d1-r-r2"]["num"], o["r2"], places=9)
        self.assertEqual(self.by["d1-r-n"]["num"], o["n"])

    def test_r2_equation_matches_value(self):
        x, y = [float(a) for a in XS], [float(a) for a in YS]
        a, b = self.by["d1-r-a"]["num"], self.by["d1-r-b"]["num"]
        mean = sum(y) / len(y)
        sse = sum((yi - (a * xi + b)) ** 2 for xi, yi in zip(x, y))
        sst = sum((yi - mean) ** 2 for yi in y)
        self.assertAlmostEqual(self.by["d1-r-r2"]["num"], 1 - sse / sst, places=6)
        self.assertIn(r"\bar{y}", self.by["d1-r-r2"]["eq"])

    def test_series_statistics_follow_their_equations(self):
        y = [float(a) for a in YS]
        n = len(y)
        self.assertAlmostEqual(self.by["d1-t-1-mittel"]["num"], sum(y) / n)
        self.assertAlmostEqual(self.by["d1-t-1-delta"]["num"], y[-1] - y[0])
        self.assertAlmostEqual(self.by["d1-t-1-prozent"]["num"], 100 * (y[-1] - y[0]) / y[0])
        self.assertAlmostEqual(self.by["d1-t-1-schritt"]["num"], (y[-1] - y[0]) / (n - 1))
        steps = [100 * (y[i + 1] - y[i]) / y[i] for i in range(n - 1)]
        self.assertAlmostEqual(self.by["d1-t-1-schritt-prozent"]["num"], sum(steps) / (n - 1))
        self.assertAlmostEqual(self.by["d1-t-1-dp2"]["num"], steps[1])
        for k in ("mittel", "delta", "prozent", "schritt", "schritt-prozent", "steigung", "abfall"):
            self.assertTrue(self.by[f"d1-t-1-{k}"].get("eq"), k)

    def test_percent_is_escaped_in_equations(self):
        for v in self.vals:
            for f in ("eq", "eqn"):
                if v.get(f):
                    self.assertIsNone(re.search(r"(?<!\\)%", v[f]), v["key"])
                    self.assertEqual(CT.one_line(v[f]), v[f], v["key"])

    def test_no_double_subscript(self):
        for v in self.vals:
            for f in ("eq", "eqn", "sym"):
                self.assertNotRegex(v.get(f) or "", r"_\{[^{}]*\}_\{", v["key"])
                self.assertNotRegex(v.get(f) or "", r"(?<!\\)[@#]", v["key"])       # template placeholders are filled in

    def test_points_of_the_figure(self):
        self.assertAlmostEqual(self.by["d1-nullstelle1-x"]["num"], -1, places=5)
        self.assertAlmostEqual(self.by["d1-nullstelle2-x"]["num"], 1, places=5)
        self.assertAlmostEqual(self.by["d1-tiefpunkt1-y"]["num"], -1, places=5)

    def test_calculation_lines_keep_the_entered_equation(self):
        k = self.by["zeile-k"]
        self.assertAlmostEqual(k["num"], 40.0)
        self.assertIn("k = 2", k["eq"])
        self.assertIn(r"\frac{v}{t}", self.by["zeile-c1"]["eq"])

    def test_entered_values_have_no_equation(self):
        self.assertNotIn("eq", self.by["zeile-w"])
        self.assertNotIn("eq", self.by["zeile-L-1"])

    def test_card_has_equation_with_numbers(self):
        a = self.by["a"]
        self.assertEqual(a["group"], "Formelkarten")
        self.assertIn(r"\frac{v}{t}", a["eq"])
        self.assertIn("72", a["eqn"])
        self.assertAlmostEqual(a["num"], 2.5)

    def test_uncertainty_values_and_budget(self):
        self.assertEqual(self.by["unc-h-U"]["needs"], ["unsicherheit"])
        self.assertIn(r"k\,u", self.by["unc-h-U"]["eq"])
        self.assertAlmostEqual(self.by["unc-h-b-w-anteil"]["num"], 100.0)
        self.assertEqual(self.by["unc-h-b-w-c"]["needs"], ["unsicherheit"])

    def test_matrix_cells(self):
        self.assertEqual(self.by["matrix-A-2-1"]["num"], 3)

    def test_item_lists_are_capped(self):
        ys = [str(10 + i) for i in range(50)]
        xs = [str(i) for i in range(50)]
        req = {"envs": [{"id": "e", "items": [{"id": "c", "type": "calc", "src": "1+1"}]}], "angle": "rad",
               "plots": [{"view": {"xmin": 0, "xmax": 50, "ymin": 0, "ymax": 70}, "env": "",
                          "rows": [{"id": "t", "kind": "table", "table": {"cols": [{"name": "x1", "values": xs},
                                                                                   {"name": "y1", "values": ys}]}}]}]}
        vals, _ = values(req=req)
        keys = {v["key"] for v in vals}
        self.assertIn("d1-t-1-y30", keys)
        self.assertNotIn("d1-t-1-y31", keys)
        self.assertIn("d1-t-1-dp30", keys)
        self.assertNotIn("d1-t-1-dp31", keys)
        self.assertEqual(next(v for v in vals if v["key"] == "d1-t-1-n")["num"], 50)

    def test_english_labels(self):
        vals, _ = values("en")
        by = {v["key"]: v for v in vals}
        self.assertIn("mean", by["d1-t-1-mittel"]["label"])
        self.assertEqual(by["a"]["group"], "Formula cards")

    def test_values_switched_off_adds_nothing(self):
        d = B.build(copy.deepcopy(REQ), lang="de", include={"values": False})
        vals = next((i["values"] for i in d["items"] if i.get("kind") == "values"), [])
        self.assertFalse([v for v in vals if v["key"].startswith(("d1-", "zeile-", "matrix-"))])


if __name__ == "__main__":
    unittest.main()
