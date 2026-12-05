"""Elektrochemie tool, mode "polar": polarisation curve of a fuel cell or water electrolyser (EC-10).

Synthetic files from the model equations: fuel cell after Kim et al. (1995) U = 0.98 − 0.06 lg i − 0.18 i − 2·10⁻⁴ e^(5.5 i),
electrolyser U = 1.40 + 0.05 lg i + 0.15 i (i in A/cm², active area 5 cm²). Water voltages from the CODATA key values.
"""
from __future__ import annotations

import base64
import math
import unittest
from pathlib import Path

import numpy as np

import labbundle
from labcalc import polcurve as PC
from werk import bundle as B
from werk import charts as CH
from werk import tools as T

A = 5.0
PAGE = Path(__file__).resolve().parents[1] / "werk" / "static" / "index.html"


def table(i, U):
    return "E (V);I (A)\n" + "\n".join(f"{u:.7f};{x * A:.7f}" for u, x in zip(U, i)) + "\n"


IF = np.linspace(0.0, 1.4, 57)                                          # i = 0 is the open-circuit row, left out of the fit
UF = np.where(IF > 0, 0.98 - 0.06 * np.log10(np.maximum(IF, 1e-9)) - 0.18 * IF - 2e-4 * np.exp(5.5 * IF), 1.0)
IE = np.linspace(0.02, 2.0, 30)
UE = 1.40 + 0.05 * np.log10(IE) + 0.15 * IE
CTX = T.Ctx({"fc": {"kind": "table", "name": "fc.csv", "obj": table(IF, UF)},
             "el": {"kind": "table", "name": "el.csv", "obj": table(IE, UE)}})


def run(item, **kw):
    return T.run("elektrochemie", {"item": item, "mode": "polar", "device": "fuelcell" if item == "fc" else "electrolyser",
                                   "area": A, "T": 25, **kw}, CTX)


class FuelCell(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = run("fc")

    def test_fit_recovers_the_model(self):
        f = self.r["fit"]
        for k, v in (("E0", 0.98), ("b", 0.06), ("R", 0.18), ("m", 2e-4), ("n", 5.5)):
            self.assertAlmostEqual(f[k] / v, 1, delta=1e-4, msg=k)
        self.assertEqual(self.r["n_fit"], 56)

    def test_power_maximum_is_the_reference(self):
        P = UF * IF
        k = int(np.argmax(P))
        self.assertAlmostEqual(self.r["power"]["P_max"], P[k], places=6)
        self.assertEqual(self.r["at_src"], "pmax")
        self.assertAlmostEqual(self.r["U_at"], UF[k], places=6)
        w = PC.water_voltages()
        self.assertAlmostEqual(self.r["eff"]["hhv"], UF[k] / w["E_tn"], places=6)
        self.assertAlmostEqual(math.log10(self.r["i0"]), (self.r["fit"]["E0"] - w["E_rev"]) / self.r["fit"]["b"], places=9)
        self.assertEqual([v for v in self.r["views_info"]], ["polar", "leistung"])

    def test_reference_current_outside_is_refused(self):
        self.assertAlmostEqual(run("fc", i_at=0.5)["U_at"], float(np.interp(0.5, IF[1:], UF[1:])), places=6)
        with self.assertRaises(T.ToolError):
            run("fc", i_at=3)


class Electrolyser(unittest.TestCase):
    def test_fit_efficiency_and_views(self):
        r = run("el", T=80)
        self.assertAlmostEqual(r["fit"]["b"], 0.05, places=5)
        self.assertAlmostEqual(r["fit"]["R"], 0.15, places=5)
        self.assertEqual(r["at_src"], "one")
        self.assertAlmostEqual(r["U_at"], float(np.interp(1.0, IE, UE)), places=6)
        w = PC.water_voltages(353.15)
        self.assertAlmostEqual(r["eff"]["hhv"], w["E_tn"] / r["U_at"], places=9)
        self.assertIsNone(r["power"])
        self.assertEqual(list(r["views_info"]), ["polar"])

    def test_wrong_device_is_refused(self):
        with self.assertRaises(T.ToolError):
            run("el", device="battery")


class Report(unittest.TestCase):
    def test_values_figures_and_sources(self):
        for item in ("fc", "el"):
            for lang in ("de", "en"):
                with self.subTest(item=item, lang=lang):
                    req = {"item": item, "mode": "polar", "device": "fuelcell" if item == "fc" else "electrolyser", "area": A, "T": 25}
                    b = B.build({"sections": [{"tool": "elektrochemie", "req": req}], "lang": lang, "describe_figures": True}, CTX, {})
                    vals = [v for it in b["items"] if it.get("kind") == "values" for v in it["values"]]
                    keys = {v["key"] for v in vals}
                    self.assertTrue({"elektrochemie-polB", "elektrochemie-polR", "elektrochemie-polUat", "elektrochemie-polEffH",
                                     "elektrochemie-polErev", "elektrochemie-polEtn"} <= keys)
                    self.assertEqual(labbundle.disclosure_gaps(vals), {"no_values": [], "no_equation": []})
                    figs = {it.get("id") for it in b["items"] if it.get("kind") == "figure"}
                    self.assertEqual(figs, {"elektrochemie-polar", "elektrochemie-leistung"} if item == "fc" else {"elektrochemie-polar"})
                    tex = "".join(base64.b64decode(f).decode("utf-8") if isinstance(f, str) else str(f)
                                  for n, f in b["files"].items() if n.endswith(".tex"))
                    self.assertIn(r"\cite{cox1989}", tex)
                    self.assertIn(r"\cite{kim1995}" if item == "fc" else r"\cite{larminie2003}", tex)
                    self.assertNotIn("½", tex)

    def test_figures_draw_with_all_parts(self):
        r = run("fc")
        for lang in ("de", "en"):
            self.assertTrue(CH.fig_polar(r, lang, {"punkte", "modell", "bezug", "k.rev", "k.tn", "k.b", "k.R", "k.eff"}))
            self.assertTrue(CH.fig_power(r, lang, {"kurve", "pmax", "k.u"}))


class Page(unittest.TestCase):
    def test_mode_is_wired(self):
        p = PAGE.read_text("utf-8")
        for s in ('polar: L("Polarisationskurve', 'r.mode === "polar"', 'device: i.device || "fuelcell"', '"elektrochemie-" + k', 'K("polPmax")'):
            self.assertIn(s, p)


if __name__ == "__main__":
    unittest.main()
