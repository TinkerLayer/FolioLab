"""Korrosion tool: several samples in one figure (EC-5).

Synthetic Butler–Volmer curves (β_a 60, β_c 120 mV/dec) with known E_corr and i_corr; each overlaid curve must give the
same values as the tool run on that file alone, and the statistics must equal mean and sample standard deviation.
"""
from __future__ import annotations

import base64
import math
import unittest
from pathlib import Path

import numpy as np

import labbundle
from werk import bundle as B
from werk import charts as CH
from werk import tools as T

PAGE = Path(__file__).resolve().parents[1] / "werk" / "static" / "index.html"
SETS = ((-0.45, 2.0, 1.0), (-0.42, 3.0, 1.0), (-0.48, 1.5, 2.0))       # E_corr [V], i_corr [µA/cm²], area [cm²]


def curve(Ec, ic, A):
    E = np.linspace(Ec - 0.30, Ec + 0.30, 301)
    j = ic * (10 ** ((E - Ec) / 0.060) - 10 ** (-(E - Ec) / 0.120))
    return "E (V);I (A)\n" + "\n".join(f"{e:.6f};{x * 1e-6 * A:.6e}" for e, x in zip(E, j)) + "\n"


CTX = T.Ctx({f"s{k}": {"kind": "table", "name": "probe.csv", "obj": curve(*s)} for k, s in enumerate(SETS)})
REQ = {"item": "s0", "ident": False, "overlay_items": ["s1", "s2", "s0"], "overlay_area": {"s2": 2}}


class Overlay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = T.run("korrosion", dict(REQ), CTX)
        cls.ov = cls.r["overlay"]

    def test_each_curve_is_evaluated_like_the_sample(self):
        sam = self.ov["samples"]
        self.assertEqual([s["item"] for s in sam], ["s0", "s1", "s2"])          # the sample once, first
        self.assertEqual([s["label"] for s in sam], ["probe.csv", "probe.csv (2)", "probe.csv (3)"])
        self.assertTrue(sam[0]["own"])
        for s in sam[1:]:
            alone = T.run("korrosion", {"item": s["item"], "ident": False, "area": s["area"]}, CTX)
            self.assertAlmostEqual(s["Ecorr"], alone["Ecorr"], places=9)
            self.assertAlmostEqual(s["icorr"], alone["icorr"], places=9)
            self.assertAlmostEqual(s["Eb"], alone["breakdown"]["E_b"], places=9)
        for s, (Ec, ic, _) in zip(sam, SETS):
            self.assertAlmostEqual(s["Ecorr"], Ec, delta=0.002)
            self.assertAlmostEqual(math.log10(s["icorr"] / ic), 0, delta=0.05)  # own area: i_corr per cm²

    def test_statistics(self):
        st = self.ov["stats"]
        E = np.array([s["Ecorr"] for s in self.ov["samples"]])
        lg = np.log10([s["icorr"] for s in self.ov["samples"]])
        self.assertEqual(st["n"], 3)
        self.assertAlmostEqual(st["Ecorr"]["mean"], E.mean(), places=12)
        self.assertAlmostEqual(st["Ecorr"]["s"], E.std(ddof=1), places=12)
        self.assertAlmostEqual(st["icorr_gm"], 10 ** lg.mean(), places=12)
        self.assertAlmostEqual(st["icorr_factor"], 10 ** lg.std(ddof=1), places=12)
        self.assertEqual(st["Eb"]["n"], 3)

    def test_breakdown_only_where_it_happens(self):
        st = T.overlay_stats([{"Ecorr": -0.4, "icorr": 1.0, "Eb": 0.2}, {"Ecorr": -0.5, "icorr": 10.0, "Eb": None}])
        self.assertEqual((st["Eb"]["n"], st["Eb"]["s"]), (1, None))
        self.assertAlmostEqual(st["icorr_gm"], math.sqrt(10), places=12)

    def test_limits(self):
        self.assertNotIn("overlay", T.run("korrosion", {"item": "s0", "ident": False, "overlay_items": ["s0"]}, CTX))
        many = T.Ctx({f"m{k}": {"kind": "table", "name": f"m{k}.csv", "obj": curve(-0.45, 2.0, 1.0)} for k in range(10)})
        with self.assertRaises(T.ToolError):
            T.run("korrosion", {"item": "m0", "ident": False, "overlay_items": [f"m{k}" for k in range(1, 10)]}, many)

    def test_report_values_table_figure(self):
        for lang in ("de", "en"):
            with self.subTest(lang=lang):
                b = B.build({"sections": [{"tool": "korrosion", "req": dict(REQ)}], "lang": lang, "describe_figures": True}, CTX, {})
                vals = [v for it in b["items"] if it.get("kind") == "values" for v in it["values"]]
                keys = {v["key"] for v in vals}
                self.assertTrue({"korrosion-ovN", "korrosion-ovEm", "korrosion-ovEs", "korrosion-ovIgm", "korrosion-ovF",
                                 "korrosion-ovEbm", "korrosion-ovEbs"} <= keys)
                self.assertEqual(labbundle.disclosure_gaps(vals), {"no_values": [], "no_equation": []})
                ids = {it.get("id") for it in b["items"] if it.get("kind") in ("figure", "table")}
                self.assertIn("korrosion-vergleich", ids)
                tex = "".join(base64.b64decode(f).decode("utf-8") if isinstance(f, str) else str(f)
                              for n, f in b["files"].items() if n.endswith(".tex"))
                self.assertIn(r"\cite{astmg5}", tex.replace("~", ""))

    def test_figure_draws_with_all_parts(self):
        for lang in ("de", "en"):
            self.assertTrue(CH.fig_overlay(self.ov, lang, {"ecorr", "mittel", "eb", "k.n", "k.ecorr", "k.icorr", "k.eb"}))
            self.assertTrue(CH.fig_overlay(self.ov, lang))

    def test_view_and_page(self):
        self.assertIn("vergleich", self.r["views_info"])
        p = PAGE.read_text("utf-8")
        for s in ('overlay_items: [], overlay_area: {}', 'data-ovl', 'v === "vergleich" ? (r.overlay ? "vergleich" : "")',
                  '["vergleich", "Mehrere Proben", "Several samples"]', 'dKey("korrosion-ovEm"'):
            self.assertIn(s, p)


if __name__ == "__main__":
    unittest.main()
