"""Result disclosure (docs/RULES.md, rule 11): every value of the catalogue says how it came about.

Synthetic curves only. A calculated value carries its equation and the same equation with the numbers put in; anything
else says what it is (measured, input, literature, count).
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (str(ROOT), str(ROOT.parents[1] / "sdk" / "python"), str(ROOT / "tests")):
    if p not in sys.path:
        sys.path.insert(0, p)

import matplotlib

matplotlib.use("Agg")

import labbundle
from flps import analyse, bundle
import zvsynth as Z
from test_value_catalogue import ONLY_VALUES, measure, values_of

UNC = {"method": "gum", "p": 0.95, "force_class": "kraft-iso7500-1", "specs": {"l0_mm": {"parts": [{"kind": "u", "u": 0.05}]}}}
EQUATIONS = [{"id": "q", "sym": "Q_x", "expr": "Fmax/2", "unit": "N", "digits": 4}]


def steel(name, **cfg):
    e, s = Z.with_break(*Z.steel())
    raw, nm, c = Z.make(e, s, name)
    k = analyse.Config.from_dict({**c, "material_ref": "EN AW-5052-H38", **cfg})
    return analyse.run(Z.parse_bytes(raw, nm), k), raw, nm, k


def catalogue(runs, lang="de"):
    req = {"items": [{"name": n, "config": c.to_dict()} for _r, _x, n, c in runs]}
    out = bundle.build([x[0] for x in runs], {n: x for _r, x, n, _c in runs}, req, lang=lang, include=ONLY_VALUES)
    return next(i["values"] for i in out["items"] if i["kind"] == "values"), out


class Coverage(unittest.TestCase):
    def assert_covered(self, vals):
        self.assertTrue(vals)
        gaps = labbundle.disclosure_gaps(vals)
        self.assertEqual(gaps["no_values"], [])
        self.assertEqual(gaps["no_equation"], [])

    def test_force_and_stress_with_peaks(self):
        for a0 in (None, 4.0):
            run = measure(a0=a0)
            for lang in ("de", "en"):
                with self.subTest(a0=a0, lang=lang):
                    self.assert_covered(values_of([run[0]], [run], lang))

    def test_iso_values_uncertainty_and_own_equation(self):
        run = steel("a", su_mm2=12.0, lu_mm=60.0, unc=UNC, equations=EQUATIONS)
        for lang in ("de", "en"):
            with self.subTest(lang=lang):
                vals, out = catalogue([run], lang)
                self.assert_covered(vals)
                self.assertFalse([w for w in out.get("warnings", []) if "disclosure" in str(w)])

    def test_series(self):
        runs = [steel("s1", unc=UNC), steel("s2", unc=UNC), steel("s3", unc=UNC)]
        vals, _out = catalogue(runs)
        self.assert_covered(vals)
        self.assertTrue(any(v["key"].startswith("serie-") and v.get("eqn") for v in vals))

    def test_one_line_math(self):
        run = steel("a", unc=UNC, equations=EQUATIONS)
        vals, _out = catalogue([run], "en")
        for v in vals:
            for field in ("eq", "eqn"):
                t = v.get(field) or ""
                self.assertEqual(t.count("{"), t.count("}"), v["key"])
                self.assertNotIn("$", t, v["key"])
                self.assertNotIn("\n", t, v["key"])
                self.assertNotIn("@", t, v["key"])
                self.assertNotIn("{,}", t, v["key"])       # English keeps the decimal point


class Numbers(unittest.TestCase):
    """The equation with numbers holds the numbers of the calculation."""

    def setUp(self):
        self.run_ = measure(a0=4.0)
        self.r = self.run_[0]
        self.vals = {v["key"]: v for v in values_of([self.r], [self.run_], "de")}

    @staticmethod
    def de(value, digits):
        return f"{value:.{digits}f}".replace(".", "{,}")

    def test_stress_at_a_peak(self):
        e = self.r.kv["peaks"]["list"][0]
        eqn = self.vals["pk1-y"]["eqn"]
        self.assertIn(self.de(e["F"], 1), eqn)
        self.assertIn(self.de(self.r.a0, 4), eqn)
        self.assertIn(self.de(e["y"], 1), eqn)

    def test_ratio_of_two_peaks(self):
        pts = self.r.kv["peaks"]["list"]
        eqn = self.vals["pk2-ratio"]["eqn"]
        self.assertIn(self.de(pts[1]["F"], 1), eqn)
        self.assertIn(self.de(pts[0]["F"], 1), eqn)
        self.assertIn(self.de(pts[1]["ratio"], 3), eqn)

    def test_decimal_comma_only_in_german(self):
        self.assertTrue(re.search(r"\d\{,\}\d", self.vals["pk1-y"]["eqn"]))


if __name__ == "__main__":
    unittest.main()
