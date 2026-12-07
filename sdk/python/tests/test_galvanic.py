"""Galvanic series, couples and the Evans coupling of two curves (EC-5); synthetic curves only."""
import json
import unittest
from pathlib import Path

import numpy as np

from labcalc import galvanic as G


def bv(E, Ecorr, i0, ba=0.06, bc=0.12):
    """Net Butler–Volmer-type current density (signed) around Ecorr."""
    eta = np.asarray(E) - Ecorr
    return i0 * (10 ** (eta / ba) - 10 ** (-eta / bc))


class SeriesTest(unittest.TestCase):
    def test_sorted_active_to_noble_with_sources(self):
        s = G.series()
        self.assertEqual(s[0]["id"], "mg")
        self.assertEqual(s[-1]["id"], "graphite")
        self.assertTrue(all(a["mid"] <= b["mid"] for a, b in zip(s, s[1:])))
        self.assertTrue(all(r["E"][0] <= r["E"][1] for r in s))
        checks = json.loads((Path(G.__file__).with_name("data") / "source_checks.json").read_text("utf-8"))["checks"]
        for k in G.cite_keys():
            self.assertIn(k, checks)
        self.assertEqual(G.info()["limits_V"], {"harsh": 0.15, "normal": 0.30, "controlled": 0.50})

    def test_rows_checked_against_the_aca_table(self):
        """2026-12-07: 316 active had the Ni-Resist range and copper a lower end of -0.57 V (ACA table, V vs SCE)."""
        by = {r["id"]: r for r in G.series()}
        self.assertEqual(by["ss316_a"]["E"], [-0.46, -0.33])
        self.assertEqual(by["cu"]["E"], [-0.37, -0.30])

    def test_couple_zinc_steel_and_limits(self):
        c = G.couple("steel", "zn")
        self.assertEqual(c["anode"]["id"], "zn")
        self.assertAlmostEqual(c["dE"], (-0.655) - (-1.005), places=9)
        self.assertAlmostEqual(c["dE_max"], -0.60 - (-1.03), places=9)
        self.assertAlmostEqual(c["dE_min"], -0.71 - (-0.98), places=9)
        self.assertFalse(c["compatible"])
        self.assertTrue(G.couple("ss316_p", "ti", "harsh")["compatible"])
        self.assertTrue(G.couple("Zinc", "Magnesium and alloys", area_ratio=10)["large_cathode"])
        self.assertEqual(G.couple("cu", "cu")["dE"], 0)
        for bad in (("zn", "unobtainium"), ("zn", "cu", "marine")):
            with self.assertRaises(G.GalvanicError):
                G.couple(*bad)
        with self.assertRaises(G.GalvanicError):
            G.couple("zn", "cu", area_ratio=0)


class EvansTest(unittest.TestCase):
    def test_couple_potential_and_current_match_the_model(self):
        E = np.round(np.arange(-1.2, 0.0001, 0.002), 4)
        j1 = bv(E, -0.95, 5.0)                       # active metal (anode)
        j2 = bv(E, -0.40, 0.5)                       # noble metal (cathode)
        A1, A2 = 1.0, 4.0
        r = G.evans(E, np.abs(j1), A1, E, np.abs(j2), A2)
        # reference: solve A1 j1 + A2 j2 = 0 densely
        g = np.linspace(-0.95, -0.40, 200001)
        tot = A1 * bv(g, -0.95, 5.0) + A2 * bv(g, -0.40, 0.5)
        Eref = g[np.argmin(np.abs(tot))]
        self.assertAlmostEqual(r["E_couple"], Eref, delta=0.003)
        self.assertEqual(r["anode"], 1)
        Iref = A1 * bv(Eref, -0.95, 5.0)
        self.assertAlmostEqual(r["I_galv"] / Iref, 1.0, delta=0.05)
        self.assertAlmostEqual(r["j_anode"], r["I_galv"] / A1, places=12)
        self.assertAlmostEqual(r["Ecorr"][0], -0.95, delta=0.003)
        # swapping the electrodes swaps the anode index only
        r2 = G.evans(E, np.abs(j2), A2, E, np.abs(j1), A1)
        self.assertEqual(r2["anode"], 2)
        self.assertAlmostEqual(r2["E_couple"], r["E_couple"], places=9)

    def test_larger_cathode_raises_the_galvanic_current(self):
        E = np.round(np.arange(-1.2, 0.0001, 0.002), 4)
        j1, j2 = np.abs(bv(E, -0.95, 5.0)), np.abs(bv(E, -0.40, 0.5))
        small = G.evans(E, j1, 1, E, j2, 1)["I_galv"]
        big = G.evans(E, j1, 1, E, j2, 10)["I_galv"]
        self.assertGreater(big, small)

    def test_no_overlap_or_no_crossing(self):
        E1 = np.linspace(-1.2, -0.9, 50)
        E2 = np.linspace(-0.5, -0.2, 50)
        with self.assertRaises(G.GalvanicError):
            G.evans(E1, np.abs(bv(E1, -1.0, 1)), 1, E2, np.abs(bv(E2, -0.3, 1)), 1)
        E = np.linspace(-0.3, -0.1, 50)                                    # both curves fully anodic here
        with self.assertRaises(G.GalvanicError):
            G.evans(E, np.abs(bv(E, -1.0, 1)), 1, E, np.abs(bv(E, -0.9, 1)), 1)
        with self.assertRaises(G.GalvanicError):
            G.evans(E, np.ones(50), 0, E, np.ones(50), 1)


if __name__ == "__main__":
    unittest.main()
