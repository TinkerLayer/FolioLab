"""labcalc.polarisation: synthetic OCP and polarisation curves (no measurement files)."""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from labcalc import polarisation as PZ  # noqa: E402


def synthetic_pdp(Ecorr=-0.25, icorr=0.5, ba=80.0, bc=120.0, E_pass=0.0, j_pass=2.0, E_b=0.35, E_end=1.0, step=0.01):
    """Butler-Volmer around E_corr, a passive plateau from E_pass, breakdown at E_b (current climbs 1 decade per 50 mV)."""
    E = np.arange(Ecorr - 0.3, E_end + 1e-9, step)
    eta = E - Ecorr
    j = icorr * (10 ** (eta / (ba / 1e3)) - 10 ** (-eta / (bc / 1e3)))
    j = np.where((E >= E_pass) & (E < E_b), j_pass, j)
    j = np.where(E >= E_b, j_pass * 10 ** ((E - E_b) / 0.05), j)
    return E, j


class OcpTest(unittest.TestCase):
    def test_final_value_and_drift(self):
        t = np.arange(0, 180.1, 0.1)
        E = -0.45 + 1e-5 * t                                   # 0.6 mV/min
        r = PZ.ocp_summary(t, E, 60, 1.0)
        self.assertAlmostEqual(r["drift"], 0.6, places=6)
        self.assertAlmostEqual(r["E_end"], float(E[t >= 120].mean()), places=9)
        self.assertEqual(r["n"], int((t >= 120).sum()))
        self.assertTrue(r["stable"])
        self.assertEqual(r["shape"], "ennobling")
        self.assertFalse(PZ.ocp_summary(t, -0.45 + 5e-5 * t, 60, 1.0)["stable"])     # 3 mV/min

    def test_short_record_uses_last_third_and_peak_shape(self):
        t = np.arange(0, 30.1, 0.1)
        E = -0.6 + 0.02 * np.exp(-((t - 10) / 4) ** 2)
        r = PZ.ocp_summary(t, E, 60, 1.0)
        self.assertAlmostEqual(r["window_s"], 10.0, places=6)
        self.assertEqual(r["shape"], "peak")


class PdpTest(unittest.TestCase):
    def test_passive_region_and_breakdown(self):
        E, j = synthetic_pdp()
        pas = PZ.passive_region(E, j, -0.25)
        self.assertIsNotNone(pas)
        self.assertAlmostEqual(pas["j_pass"], 2.0, places=9)
        self.assertLess(abs(pas["E0"] - 0.0), 0.02)
        self.assertLess(abs(pas["E1"] - 0.34), 0.02)
        self.assertLess(PZ.breakdown(E, j, -0.25, 100.0)["E_b"], 0.0)      # the active peak before passivation
        b = PZ.breakdown(E, j, -0.25, 100.0, E_from=pas["E0"])
        # j = 2·10^((E − 0.35)/0.05) = 100 → E = 0.35 + 0.05·lg 50 = 0.4349
        self.assertAlmostEqual(b["E_b"], 0.35 + 0.05 * np.log10(50), delta=0.003)

    def test_active_metal_has_no_passive_region(self):
        E, j = synthetic_pdp(E_pass=10, E_b=10, E_end=0.5)       # Butler-Volmer only
        self.assertIsNone(PZ.passive_region(E, j, -0.25))
        self.assertIsNotNone(PZ.breakdown(E, j, -0.25, 100.0))  # the anodic branch crosses 100 µA/cm²

    def test_current_limit_is_not_passivity(self):
        E = np.arange(-0.2, 1.0, 0.01)
        j = np.full(len(E), 3e5)                                 # 0.3 A/cm² flat: compliance, not a passive film
        self.assertIsNone(PZ.passive_region(E, j, -0.3))

    def test_control_check_and_transients(self):
        Ea = np.arange(0, 1.0, 0.1)
        Ew = Ea.copy()
        Ew[7:] -= 0.2
        self.assertEqual(PZ.control_check(Ea, Ew).sum(), 3)
        E = np.arange(0, 0.5, 0.01)
        j = np.ones(len(E))
        j[10] = 5; j[11] = 1                                     # one burst, drops by ×5
        j[30] = 3; j[31] = 1.2                                   # ×2.5
        self.assertEqual(PZ.transients(E, j, -0.1, 0.6), 2)
        self.assertEqual(PZ.transients(E, j, 0.2, 0.6), 1)
        m = PZ.transient_points(E, j, -0.1, 0.6)                # the mask marks the peak before each drop
        self.assertEqual(list(np.flatnonzero(m)), [10, 30])
        self.assertEqual(int(m.sum()), PZ.transients(E, j, -0.1, 0.6))


class IdentifyTest(unittest.TestCase):
    def test_stainless_signature_ranks_304_first(self):
        r = PZ.identify({"Ecorr": -0.16, "passive": True, "ipass": 1.0, "Eb": 0.20, "transients": 4, "icorr": 0.8},
                        "chloride", "sce", E_max=1.6)
        self.assertTrue(r["scale_known"])
        top = [c["id"] for c in r["candidates"][:2]]
        self.assertIn("ss_304", top)                             # nickel shares the window: the list says so
        self.assertEqual(r["note"], "ambiguous")
        c304 = next(c for c in r["candidates"] if c["id"] == "ss_304")
        self.assertEqual(c304["verdicts"]["Eb"], "ok")
        self.assertEqual(next(c for c in r["candidates"] if c["id"] == "titanium")["verdicts"]["Eb"], "no")
        self.assertEqual(r["candidates"][-1]["id"] in ("magnesium", "zinc"), True)
        # each candidate carries a short bilingual name and the windows it was scored against (for the signature figure)
        self.assertEqual(c304["short"][1], "304")
        self.assertEqual(len(c304["short"]), 2)
        w = c304["windows"]
        self.assertTrue({"Ecorr", "passive", "ipass", "Eb", "transients", "icorr"} <= set(w), w)
        self.assertLessEqual(w["Eb"][0], 0.20)
        self.assertGreaterEqual(w["Eb"][1], 0.20)                # the verdict "ok" means the observation lies inside
        self.assertEqual(next(c for c in r["candidates"] if c["id"] == "titanium")["windows"]["Eb"], "none")   # no breakdown expected: "no"

    def test_titanium_signature(self):
        r = PZ.identify({"Ecorr": -0.50, "passive": True, "ipass": 40.0, "Eb": 1.59, "transients": 0, "icorr": 0.5},
                        "chloride", "sce", E_max=2.0)
        self.assertTrue(r["transpassive"])                       # 1.59 V vs SCE is oxygen evolution, not breakdown
        self.assertEqual(r["candidates"][0]["id"], "titanium")

    def test_carbon_steel_signature(self):
        r = PZ.identify({"Ecorr": -0.70, "passive": False, "ipass": None, "Eb": -0.63, "transients": 0, "icorr": 23.0},
                        "chloride", "sce", E_max=2.0)
        self.assertEqual(r["candidates"][0]["id"], "steel_c")

    def test_reference_conversion_moves_the_windows(self):
        """−0.45 V vs Ag|AgCl(sat.) is −0.494 V vs SCE."""
        a = PZ.identify({"Ecorr": -0.45, "passive": True, "ipass": 40.0, "Eb": None, "transients": 0, "icorr": 0.5}, "chloride", "agcl_sat", 2.0)
        self.assertAlmostEqual(a["observed"]["Ecorr_sce"], -0.45 + 0.197 - 0.2412, places=6)

    def test_unknown_reference_scores_shape_only(self):
        r = PZ.identify({"Ecorr": -0.16, "passive": True, "ipass": 1.0, "Eb": 0.2, "transients": 4, "icorr": 0.8}, "chloride", None, 1.6)
        self.assertFalse(r["scale_known"])
        for c in r["candidates"]:
            self.assertEqual(c["verdicts"]["Ecorr"], "na")

    def test_every_source_key_is_listed(self):
        sig = PZ.signatures()
        keys = {k for c in sig["classes"] for k in c["src"]} | {k for r in sig["references"].values() for k in r["src"]}
        self.assertTrue(keys)
        for k in keys:
            self.assertRegex(k, r"^[a-z0-9_]+$")

    def test_chromium_steel_signature(self):
        """A ferritic/martensitic chromium steel: passive, breakdown below 0 V vs SCE (too early for 304)."""
        r = PZ.identify({"Ecorr": -0.30, "passive": True, "ipass": 5.0, "Eb": -0.08, "transients": 3, "icorr": 0.5},
                        "chloride", "sce", E_max=1.0)
        self.assertEqual(r["candidates"][0]["id"], "ss_cr")
        self.assertEqual(r["candidates"][0]["short"][1], "Cr steel")
        c304 = next(c for c in r["candidates"] if c["id"] == "ss_304")
        self.assertEqual(c304["verdicts"]["Eb"], "weak")                   # 0.08 V below the 304 window: at the edge

    def test_every_window_carries_a_check_record(self):
        """Every class and reference electrode says when and against what it was compared (ticket EC-15)."""
        sig = PZ.signatures()
        self.assertEqual(sig["checked"], "accessible")                      # accessible sources; printed books not reached
        self.assertEqual(sig["check"]["date"], "2026-12-05")
        self.assertEqual(len(sig["classes"]), 11)
        for c in sig["classes"]:
            chk = c["check"]
            self.assertIn(chk["result"], ("kept", "adjusted", "new"), c["id"])
            self.assertTrue(chk["against"] and chk["date"], c["id"])
            if chk["result"] == "adjusted":
                self.assertTrue(chk["was"], c["id"])
        for k, ref in sig["references"].items():
            if k != "she":
                self.assertTrue(ref["check"]["against"], k)
        r = PZ.identify({"Ecorr": -0.16, "passive": True, "ipass": 1.0, "Eb": 0.20, "transients": 4, "icorr": 0.8}, "chloride", "sce", E_max=1.6)
        self.assertEqual(r["checked"], "accessible")
        self.assertEqual(r["check"]["date"], "2026-12-05")

    def test_hg_hgo_reference_is_the_1m_value(self):
        """Hg|HgO in 1 M NaOH: 0.108 V vs SHE (Kawashima et al. 2023), not the 0.140 V of 0.1 M NaOH."""
        self.assertAlmostEqual(float(PZ.to_sce(0.0, "hgo_1m")), 0.108 - 0.2412, places=6)


class NovaTest(unittest.TestCase):
    def test_roles(self):
        pdp = ["Potential applied", "Time", "WE(1).Current", "WE(1).Potential", "Index", "Current range", "Overload"]
        r = PZ.nova_roles(pdp)
        self.assertEqual((r["kind"], r["E"], r["I"], r["Eappl"], r["over"]), ("nova_pdp", 3, 2, 0, 6))
        ocp = ["Time", "WE(1).Potential", "Corrected time", "Index", "dWE(1).Potential/dt", "OCP value"]
        r = PZ.nova_roles(ocp)
        self.assertEqual((r["kind"], r["t"], r["E"], r["ocp"]), ("nova_ocp", 0, 1, 5))
        self.assertEqual(PZ.nova_roles(["E", "i"])["kind"], "")


if __name__ == "__main__":
    unittest.main()
