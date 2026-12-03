"""Known substance, unknown concentration (labcalc.titration_known): fit of a measured curve and indicator end points.
Synthetic data from the forward model; the pKa values are typed so the tests do not need the optional pKa data."""
from __future__ import annotations

import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from labcalc import acidbase as AB  # noqa: E402
from labcalc import titration_known as TK  # noqa: E402

PK = "2.15; 7.20; 12.35"                             # phosphoric acid (Harris 2016)


def curve(c=0.05, V0=20.0, ct=0.1, step=0.5, Vmax=27.5, noise=0.0, seed=1):
    m, *_ = TK._setup("H3PO4", "NaOH", ct, V0, PK, 25, "en")
    at, rnd = m.pH_at(c), random.Random(seed)
    return [[round(i * step, 3), round(at(i * step) + rnd.gauss(0, noise), 3)] for i in range(int(Vmax / step) + 1)]


class Curve(unittest.TestCase):
    def test_exact_curve_gives_the_concentration(self):
        k = TK.analyse_known("H3PO4", "NaOH", 0.1, 20, points=curve(), pka=PK, lang="en")["known"]
        self.assertAlmostEqual(k["fit"]["c"], 0.05, delta=2e-4)
        self.assertEqual([t["k"] for t in k["turns"]], [1, 2])
        for t in k["turns"]:
            self.assertAlmostEqual(t["c"], 0.05, delta=0.002)
        self.assertLess(k["fit"]["rms_pH"], 0.02)
        self.assertFalse(k["checks"])

    def test_noisy_curve_and_replicates(self):
        runs = [{"name": f"run {i}", "points": curve(c=0.05 * (1 + d), noise=0.02, seed=i)} for i, d in ((2, 0.01), (3, -0.01))]
        k = TK.analyse_known("H3PO4", "NaOH", 0.1, 20, points=curve(noise=0.02), runs=runs, pka=PK, lang="en")["known"]
        self.assertEqual(len(k["runs"]), 3)
        self.assertAlmostEqual(k["runs_stats"]["mean"], 0.05, delta=0.0015)
        self.assertIsNotNone(k["runs_stats"]["ci95"])
        self.assertAlmostEqual(k["c"], k["runs_stats"]["mean"])
        self.assertTrue(k["runs"][1]["series"])

    def test_unequal_steps_are_flagged(self):
        pts = curve()
        # stretch the second step: a second acid titrated with the second proton
        bent = [[V if V <= 10 else 10 + (V - 10) * 1.4, p] for V, p in pts]
        k = TK.analyse_known("H3PO4", "NaOH", 0.1, 20, points=bent, pka=PK, lang="en")["known"]
        self.assertTrue(any("ratio" in c["text"] for c in k["checks"]))

    def test_dilution(self):
        k = TK.analyse_known("H3PO4", "NaOH", 0.1, 20, points=curve(), pka=PK, Va=5, lang="en")["known"]
        self.assertAlmostEqual(k["c_orig"], k["c"] * 4)
        with self.assertRaises(AB.AcidBaseError):
            TK.analyse_known("H3PO4", "NaOH", 0.1, 20, points=curve(), pka=PK, Va=25, lang="en")


class Ends(unittest.TestCase):
    def test_phenolphthalein_corrects_the_indicator_error(self):
        m, *_ = TK._setup("H3PO4", "NaOH", 0.1, 20, PK, 25, "en")
        V = [m.V(8.0, 0.05)] * 3                        # stopped exactly at the start of the colour change
        out = TK.analyse_known("H3PO4", "NaOH", 0.1, 20, ends=V, indicator="phenolphthalein", pka=PK, lang="en")
        e = out["known"]["ends"]
        self.assertEqual(e["pH_end"], 8.0)
        self.assertEqual(e["k"], 2)
        self.assertAlmostEqual(e["stats"]["mean"], 0.05, places=6)
        self.assertLess(e["c_naive_mean"], 0.05 * 0.97)  # taken as the equivalence point it would be too low
        self.assertTrue(out["notes"])

    def test_replicate_statistics(self):
        e = TK.analyse_known("H3PO4", "NaOH", 0.1, 20, ends="19.1; 19.3; 19.0", pH_end=8.2, pka=PK, lang="en")["known"]["ends"]
        st = e["stats"]
        self.assertEqual(st["n"], 3)
        self.assertAlmostEqual(st["ci95"], TK.t95(2) * st["s"] / 3 ** 0.5)
        self.assertLess(e["c_pm02"][1], e["c_pm02"][0])

    def test_missing_input(self):
        with self.assertRaises(AB.AcidBaseError):
            TK.analyse_known("H3PO4", "NaOH", 0.1, 20, ends="19.1", pka=PK, lang="en")          # no end pH
        with self.assertRaises(AB.AcidBaseError):
            TK.analyse_known("H3PO4", "NaOH", 0.1, 20, pka=PK, lang="en")                       # nothing measured
        with self.assertRaises(AB.AcidBaseError):
            TK.analyse_known("H3PO4", "HCl", 0.1, 20, ends="5", pH_end=8, pka=PK, lang="en")   # acid with acid


class SlowElectrode(unittest.TestCase):
    """A jump broader than any curve of the substance (slow electrode): c comes from the first turning point."""

    def test_exact_curve_keeps_the_fit(self):
        k = TK.analyse_known("H3PO4", "NaOH", 0.1, 20, points=curve(), pka=PK, lang="en")["known"]
        self.assertEqual(k["method"], "fit")

    def test_smeared_jump_uses_the_turning_point(self):
        pts = curve(step=0.1)
        win = lambda i: pts[max(0, i - 15):i + 16]                     # centred: broadens the jump without moving it
        wide = [[V, sum(p for _, p in win(i)) / len(win(i))] for i, (V, _) in enumerate(pts)]
        k = TK.analyse_known("H3PO4", "NaOH", 0.1, 20, points=wide, pka=PK, lang="en")["known"]
        self.assertEqual(k["method"], "turn")
        self.assertEqual(k["k_use"], 1)
        self.assertAlmostEqual(k["c"], 0.05, delta=0.05 * 0.02)
        t = k["turns"][0]
        self.assertAlmostEqual(t["step"], 0.1, places=6)
        self.assertGreater(k["u_c"], 0)


class MeasuredPka(unittest.TestCase):
    """pKa (pKb) of each step from the buffer region of the measured curve, with c known."""

    def test_exact_curve_gives_back_the_pka(self):
        k = TK.analyse_known("H3PO4", "NaOH", 0.1, 20, points=curve(step=0.25), pka=PK, lang="en")["known"]
        got = {p["step"]: p for p in k["pka_meas"]}
        self.assertEqual(sorted(got), [1, 2])                         # pKa3 = 12.35 shows no buffer below pH 12
        self.assertAlmostEqual(got[1]["pKa"], 2.15, delta=0.01)
        self.assertAlmostEqual(got[2]["pKa"], 7.20, delta=0.01)
        self.assertGreater(got[1]["pH_half"] - 2.15, 0.1)               # half equivalence is not pKa1 here
        self.assertNotIn("pKb", got[1])                                # an acid: no pKb

    def test_shifted_ph_is_flagged(self):
        pts = [[V, p + 0.7] for V, p in curve(step=0.25)]
        k = TK.analyse_known("H3PO4", "NaOH", 0.1, 20, points=pts, pka=PK, lang="en")["known"]
        self.assertTrue(any("literature" in c["text"] for c in k["checks"]))

    def test_base_gives_pkb(self):
        m, *_ = TK._setup("NH3", "HCl", 0.1, 20, "9.25", 25, "en")
        at = m.pH_at(0.05)
        pts = [[0.2 * i, round(at(0.2 * i), 4)] for i in range(80)]
        k = TK.analyse_known("NH3", "HCl", 0.1, 20, points=pts, pka="9.25", lang="en")["known"]
        p = k["pka_meas"][0]
        self.assertAlmostEqual(p["pKa"], 9.25, delta=0.01)
        self.assertAlmostEqual(p["pKb"], m.kw - 9.25, delta=0.01)

    def test_runs_give_a_mean_per_step(self):
        k = TK.analyse_known("H3PO4", "NaOH", 0.1, 20, points=curve(step=0.25), runs=[{"name": "b", "points": curve(step=0.25, noise=0.01, seed=3)}],
                             pka=PK, lang="en")["known"]
        st = {p["step"]: p for p in k["pka_stats"]}
        self.assertEqual(st[2]["n"], 2)
        self.assertAlmostEqual(st[2]["mean"], 7.20, delta=0.05)


class UnknownEnds(unittest.TestCase):
    """Unknown sample (empty sample field), titrated with HCl to the phenolphthalein end point."""

    def test_equivalents_and_strong_base_first(self):
        out = TK.analyse_known("", "HCl", 0.01, 25, ends="5.0; 5.05; 4.95", indicator="phenolphthalein", lang="en")
        k = out["known"]
        self.assertTrue(k["unknown"])
        self.assertEqual(k["ends"]["pH_end"], 8.0)        # colourless form: the end is the low end of the range, also when falling
        for n, V in zip(k["ends"]["n"], (5.0, 5.05, 4.95)):
            self.assertAlmostEqual(n, 0.01 * V, places=12)   # n = c·V in mmol, no assumption about the sample
        self.assertAlmostEqual(k["ends"]["n_stats"]["mean"], 0.05, places=10)
        self.assertAlmostEqual(k["c"], 0.002, places=10)    # c_eq = n/V0
        top = k["candidates"][0]
        self.assertTrue(top["strong"])
        self.assertEqual(top["rating"], "good")

    def test_dilution_and_errors(self):
        k = TK.analyse_known("", "HCl", 0.01, 25, ends="5.0", pH_end="8.2", Va=10, lang="en")["known"]
        self.assertAlmostEqual(k["c_orig"], 0.002 * 2.5, places=10)
        with self.assertRaises(AB.AcidBaseError):
            TK.endpoints_unknown("HCl", 0.01, 25, "5.0", lang="en")                 # no end pH, no indicator


class Closed(unittest.TestCase):
    def test_volume_formula_matches_the_forward_model(self):
        m, *_ = TK._setup("H3PO4", "NaOH", 0.1, 20, PK, 25, "en")
        at = m.pH_at(0.05)
        for V in (2.0, 9.0, 15.0, 21.0, 26.0):
            self.assertAlmostEqual(m.V(at(V), 0.05), V, delta=1e-6 * 26)


if __name__ == "__main__":
    unittest.main()
