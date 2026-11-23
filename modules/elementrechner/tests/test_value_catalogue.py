"""Report values of the Elementrechner: what the figures, panels and tables show is available as a value, with group and
equation. Synthetic data; the equations are checked against the numbers they stand for."""
import copy
import math
import os
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

from elementrechner import analysis as AN  # noqa: E402
from elementrechner import bundle as B  # noqa: E402
from elementrechner import catalogue as CT  # noqa: E402

R = 8.314462618
TS = [300, 310, 320, 330, 340, 350]
KS = [1e10 * math.exp(-75000 / (R * T)) for T in TS]
TIMES = [0, 60, 120, 240, 480]
CONC = [0.1 * math.exp(-2e-3 * t) for t in TIMES]
STATE = {"species": ["NaCl"],
         "nuclear": [{"kind": "decay", "req": {"T_half": 10, "t": 25, "t_unit": "d", "N0": 1e6}}],
         "kinetics": [{"kind": "arrhenius", "req": {"T": " ".join(map(str, TS)), "k": " ".join(f"{k:.8e}" for k in KS), "unit_k": "s⁻¹"}},
                      {"kind": "order", "req": {"t": " ".join(map(str, TIMES)), "c": " ".join(f"{c:.10f}" for c in CONC)}},
                      {"kind": "sim", "req": {"model": "consec", "params": {"k1": 0.3, "k2": 0.1, "a0": 1}}}],
         "prep": [{"kind": "series", "req": {"c0": 1, "unit": "mol/L", "factor": 10, "steps": 3, "V": 10}}],
         "empirical": {"fractions": {"C": 40.0, "H": 6.7, "O": 53.3}, "M": 180.16}}


def values(lang="de", state=None):
    d = B.build({"state": copy.deepcopy(state or STATE)}, lang)
    return next(i["values"] for i in d["items"] if i.get("kind") == "values"), d


class Catalogue(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["FOLIO_STRICT_IDS"] = "1"
        cls.vals, cls.bundle = values()
        cls.by = {v["key"]: v for v in cls.vals}
        cls.res = AN.run({**copy.deepcopy(STATE), "lang": "de"})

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

    def test_key_rows_of_the_arrhenius_fit_are_values(self):
        r = self.res["kinetics"][0]["result"]
        self.assertAlmostEqual(self.by["ea-1"]["num"], r["Ea_kJ"], places=9)
        self.assertAlmostEqual(self.by["kin1-uEa"]["num"], r["u_Ea_kJ"], places=12)
        self.assertAlmostEqual(self.by["kin1-lnA"]["num"], r["lnA"], places=9)
        self.assertAlmostEqual(self.by["kin1-r2"]["num"], r["r2"], places=12)
        self.assertEqual(self.by["kin1-n"]["num"], 6)
        for k in ("ea-1", "a-1", "kin1-lnA", "kin1-r2", "kin1-uA"):
            self.assertTrue(self.by[k].get("eq"), k)

    def test_arrhenius_equation_matches_value(self):
        x, y = [1 / t for t in TS], [math.log(k) for k in KS]
        n, mx, my = len(x), sum(x) / len(x), sum(y) / len(y)
        slope = sum((a - mx) * (b - my) for a, b in zip(x, y)) / sum((a - mx) ** 2 for a in x)
        self.assertAlmostEqual(self.by["ea-1"]["num"], -slope * R / 1000, places=3)
        self.assertAlmostEqual(self.by["ea-1"]["num"], 75.0, places=3)
        self.assertEqual(n, self.by["kin1-n"]["num"])
        self.assertIn(r"\frac{b\,R}{1000}", self.by["ea-1"]["eq"])

    def test_decay_percent_decline_follows_its_equation(self):
        f = math.exp(-math.log(2) / 10 * 25)
        self.assertAlmostEqual(self.by["kern1-rest"]["num"], 100 * f, places=8)
        self.assertAlmostEqual(self.by["kern1-abnahme"]["num"], 100 * (1 - f), places=8)
        self.assertAlmostEqual(self.by["kern1-N"]["num"], 1e6 * f, places=3)
        self.assertIn(r"\lambda t", self.by["kern1-abnahme"]["eq"])

    def test_order_fit_rows(self):
        r = self.res["kinetics"][1]["result"]
        best = next(f for f in r["fits"] if f["order"] == r["best"])
        self.assertAlmostEqual(self.by["k-2"]["num"], best["k"], places=12)
        self.assertAlmostEqual(self.by["k-2"]["num"], 2e-3, places=6)
        self.assertAlmostEqual(self.by["kin2-o1-th"]["num"], math.log(2) / best["k"], places=6)
        self.assertIn(r"\ln 2", self.by["kin2-o1-th"]["eq"])
        for f in r["fits"]:
            if f.get("valid"):
                self.assertAlmostEqual(self.by[f"kin2-o{f['order']}-r2"]["num"], f["r2"], places=12)

    def test_series_statistics_follow_their_equations(self):
        c = [float(f"{x:.10f}") for x in CONC]
        n = len(c)
        self.assertAlmostEqual(self.by["kin2-c-mittel"]["num"], sum(c) / n, places=9)
        self.assertAlmostEqual(self.by["kin2-c-delta"]["num"], c[-1] - c[0], places=9)
        self.assertAlmostEqual(self.by["kin2-c-prozent"]["num"], 100 * (c[-1] - c[0]) / c[0], places=6)
        self.assertAlmostEqual(self.by["kin2-c-schritt"]["num"], (c[-1] - c[0]) / (n - 1), places=9)
        steps = [100 * (c[i + 1] - c[i]) / c[i] for i in range(n - 1)]
        self.assertAlmostEqual(self.by["kin2-c-schritt-prozent"]["num"], sum(steps) / (n - 1), places=6)
        for k in ("mittel", "delta", "prozent", "schritt", "schritt-prozent", "steigung"):
            self.assertTrue(self.by[f"kin2-c-{k}"].get("eq"), k)

    def test_consecutive_maximum(self):
        self.assertAlmostEqual(self.by["kin3-tb"]["num"], math.log(0.1 / 0.3) / (0.1 - 0.3), places=9)

    def test_molar_mass_equation_with_numbers(self):
        v = self.by["molmasse-nacl"]
        self.assertIn(r"\sum_i", v["eq"])
        self.assertIn("M =", v["eqn"])
        row = self.res["species"][0]["molar_mass"]["rows"]
        self.assertAlmostEqual(v["num"], sum(r["n"] * r["Ar"] for r in row), places=6)
        self.assertAlmostEqual(self.by["mm1-Na-w"]["num"] + self.by["mm1-Cl-w"]["num"], 100.0, places=8)

    def test_dilution_rows(self):
        self.assertAlmostEqual(self.by["an1-s2-c"]["num"], 0.01, places=9)
        self.assertIn("f^{s}", self.by["an1-s2-c"]["eq"])

    def test_empirical_ratio(self):
        self.assertAlmostEqual(self.by["emp-C"]["num"], self.res["empirical"]["ratio"]["C"], places=9)
        self.assertIn(r"\min_j", self.by["emp-C"]["eq"])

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

    def test_item_lists_are_capped(self):
        copied = [{"sym": f"x{i}", "label": f"Wert {i}", "value": str(i + 1), "unit": "g", "source": {"text": "Test"}} for i in range(40)]
        vals, _ = values(state={"species": ["NaCl"], "values": copied})
        keys = {v["key"] for v in vals}
        self.assertIn(f"wert-{CT.MAX_ITEMS}", keys)
        self.assertNotIn(f"wert-{CT.MAX_ITEMS + 1}", keys)

    def test_english_labels(self):
        vals, _ = values("en")
        by = {v["key"]: v for v in vals}
        self.assertIn("mean", by["kin2-c-mittel"]["label"])
        self.assertTrue(by["ea-1"]["group"].startswith("Kinetics"))
        self.assertIn("decline", by["kern1-abnahme"]["label"].lower())


if __name__ == "__main__":
    unittest.main()
