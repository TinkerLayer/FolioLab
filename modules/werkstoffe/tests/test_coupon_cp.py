"""Korrosion tool: mass-loss coupons (ASTM G1 §8.1) and cathodic protection (DNV-RP-B401 2010), ticket EC-6.

Known answers from the closed forms: CR = 8.76·10⁴·W/(A·T·ρ) in mm/a, ṁ = 2.40·10⁵·W/(A·T) in g/(m²·d) (W in g, A in cm²,
T in h, ρ in g/cm³); I_c = A·i_c·f_c, f_cm = a + b·t_f/2, M_a = I_cm·t_f·8760/(u·ε). The curve is synthetic (Butler–Volmer).
"""
from __future__ import annotations

import base64
import re
import statistics
import unittest
from pathlib import Path

import numpy as np

import labbundle
from werk import bundle as B
from werk import tools as T

PAGE = Path(__file__).resolve().parents[1] / "werk" / "static" / "index.html"


def curve():
    E = np.linspace(-0.75, -0.35, 201)
    return E.tolist(), (10e-6 * (10 ** ((E + 0.55) / 0.06) - 10 ** (-(E + 0.55) / 0.12))).tolist()


def req(**kw):
    E, i = curve()
    r = {"E": E, "i": i, "iunit": "A", "area": 1, "ident": False}
    r.update(kw)
    return r


COUPON = {"ml_W": "12,3; 11,8 12.9", "ml_A": 20, "ml_t": 168}
CP = {"cp_A": 500, "cp_tf": 25, "cp_coating": "II", "cp_climate": "temperate", "cp_depth": "0-30", "cp_anode": "al_sw",
      "cp_atype": "long_standoff"}


class Coupons(unittest.TestCase):
    def test_rate_flux_and_scatter(self):
        m = T.run("korrosion", req(ml_rho=7.87, **COUPON), T.Ctx())["coupon"]
        W = [12.3, 11.8, 12.9]
        self.assertEqual(m["n"], 3)
        self.assertAlmostEqual(m["mm_a"], 8.76e4 * statistics.mean(W) / 1000 / (20 * 168 * 7.87), places=12)
        self.assertAlmostEqual(m["flux"], 2.40e5 * statistics.mean(W) / 1000 / (20 * 168), places=12)
        per = [8.76e4 * w / 1000 / (20 * 168 * 7.87) for w in W]
        self.assertAlmostEqual(m["s"], statistics.stdev(per), places=12)
        self.assertAlmostEqual(m["rsd"], statistics.stdev(per) / statistics.mean(per), places=12)
        self.assertEqual(m["rho_from"], "coupon")
        self.assertNotIn("ratio", m)                                  # no metal: no electrochemical rate to compare with

    def test_density_from_the_metal_and_comparison(self):
        r = T.run("korrosion", req(metal="Fe", **COUPON), T.Ctx())
        m = r["coupon"]
        self.assertEqual(m["rho_from"], "metal")
        self.assertAlmostEqual(m["rho"], r["rho"])
        self.assertAlmostEqual(m["ratio"], r["rate"]["mm_a"] / m["mm_a"], places=12)
        self.assertIn("astmg1", {x["key"] if isinstance(x, dict) else x for x in r["refs"]})

    def test_without_density_only_the_flux(self):
        m = T.run("korrosion", req(**COUPON), T.Ctx())["coupon"]
        self.assertIsNone(m["rho"])
        self.assertNotIn("mm_a", m)
        self.assertGreater(m["flux"], 0)

    def test_refused_inputs(self):
        for bad in ({"ml_W": "12; abc", "ml_A": 20, "ml_t": 168}, {"ml_W": "-1", "ml_A": 20, "ml_t": 168},
                    {"ml_W": "12", "ml_t": 168}, {"ml_W": "12", "ml_A": 0, "ml_t": 168}):
            with self.subTest(bad=bad):
                with self.assertRaises(T.ToolError):
                    T.run("korrosion", req(**bad), T.Ctx())

    def test_cleaning_curve_point_b(self):
        clean = "1; 10\n2; 11\n3; 12\n4; 12,6\n5; 12,8\n6; 13"               # AB: W = 9 + n, BC: W = 11.8 + 0.2 n
        m = T.run("korrosion", req(ml_clean=clean, ml_A=20, ml_t=168, ml_rho=7.87), T.Ctx())["coupon"]
        self.assertAlmostEqual(m["clean"]["n_B"], 3.5, places=9)
        self.assertAlmostEqual(m["clean"]["W_B"], 12.5, places=9)
        self.assertTrue(m["clean"]["used"])
        self.assertAlmostEqual(m["W_mean"], 12.5, places=9)                   # point B is the mass loss of the coupon
        both = T.run("korrosion", req(ml_W="12", ml_clean=clean, ml_A=20, ml_t=168), T.Ctx())["coupon"]
        self.assertNotIn("used", both["clean"])
        self.assertEqual(both["W_mean"], 12.0)
        with self.assertRaises(T.ToolError):
            T.run("korrosion", req(ml_clean="1; 10\n2; 11\n3", ml_A=20, ml_t=168), T.Ctx())
    def test_empty_field_leaves_no_block(self):
        self.assertNotIn("coupon", T.run("korrosion", req(ml_W="  ", ml_A=20, ml_t=168), T.Ctx()))


class CathodicProtection(unittest.TestCase):
    def test_current_demand_and_anode_mass(self):
        d = T.run("korrosion", req(**CP), T.Ctx())["cp"]
        a, b = 0.05, 0.025                                            # category II, 0–30 m (Table 10-4)
        fcm, fcf = a + b * 25 / 2, a + b * 25
        self.assertAlmostEqual(d["I_ci"], 500 * 0.200 * a, places=12)  # temperate, 0–30 m: 0.200 / 0.100 / 0.130 A/m²
        self.assertAlmostEqual(d["I_cm"], 500 * 0.100 * fcm, places=12)
        self.assertAlmostEqual(d["I_cf"], 500 * 0.130 * fcf, places=12)
        self.assertAlmostEqual(d["M_a"], d["I_cm"] * 25 * 8760 / (0.90 * 2000), places=9)

    def test_bare_steel_and_refusals(self):
        d = T.run("korrosion", req(cp_A=10, cp_tf=20, cp_climate="arctic", cp_depth=">300", cp_anode="zn_sw", cp_atype="bracelet"), T.Ctx())["cp"]
        self.assertEqual(d["f_c"]["fcm"], 1.0)
        self.assertAlmostEqual(d["M_a"], 10 * 0.110 * 20 * 8760 / (0.80 * 780), places=9)
        for bad in ({"cp_A": 10, "cp_climate": "lunar"}, {"cp_A": 10, "cp_coating": "IV"}, {"cp_A": 0}):
            with self.subTest(bad=bad):
                with self.assertRaises(T.ToolError):
                    T.run("korrosion", req(**bad), T.Ctx())


class Report(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = req(metal="Fe", ml_clean="1; 10\n2; 11\n3; 12\n4; 12,6\n5; 12,8", **COUPON, **CP)
        cls.b = {lang: B.build({"sections": [{"tool": "korrosion", "req": r}], "lang": lang}, T.Ctx(), {}) for lang in ("de", "en")}

    def values(self, lang):
        return [v for it in self.b[lang]["items"] if it.get("kind") == "values" for v in it["values"]]

    def tex(self, lang):
        return "".join(base64.b64decode(f).decode("utf-8") if isinstance(f, str) else str(f)
                       for n, f in self.b[lang]["files"].items() if n.endswith(".tex"))

    def test_values_with_equations(self):
        for lang in ("de", "en"):
            with self.subTest(lang=lang):
                vals = self.values(lang)
                by = {v["key"]: v for v in vals}
                for k in ("mlCR", "mlFlux", "mlRatio", "mlRsd", "mlS", "mlW", "mlWB", "mlnB", "cpIci", "cpIcm", "cpIcf", "cpM", "cpfcm"):
                    self.assertIn("korrosion-" + k, by, k)
                self.assertEqual(labbundle.disclosure_gaps(vals), {"no_values": [], "no_equation": []})
                self.assertIn("8760", by["korrosion-cpM"]["eqn"])

    def test_text_cites_both_standards(self):
        for lang in ("de", "en"):
            with self.subTest(lang=lang):
                t = self.tex(lang)
                self.assertIn(r"\cite{astmg1}", t)
                self.assertIn(r"\cite{dnvrpb401}", t)
                self.assertNotRegex(t, r"\d\\,%")                     # a bare % would start a LaTeX comment


class Page(unittest.TestCase):
    def test_inputs_and_request(self):
        p = PAGE.read_text("utf-8")
        for k in ("coupon", "kks"):
            self.assertIn(f'fold("{k}"', p)
        for k in ("r.ml_W = i.ml_W", "r.cp_A = i.cp_A", "korrosion-mlCR", "korrosion-cpM"):
            self.assertIn(k, p)


if __name__ == "__main__":
    unittest.main()
