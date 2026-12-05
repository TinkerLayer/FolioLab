"""EC-6: mass-loss coupons (ASTM G1) and cathodic protection design (DNV-RP-B401)."""
import unittest

from labcalc import corrosion as C
from labcalc import expr as E
from labcalc import sources as S


class MassLossTest(unittest.TestCase):
    def test_g1_rate_and_unit_consistency(self):
        r = C.mass_loss_rate(0.1, 10.0, 720.0, 7.87)["rates"]
        self.assertAlmostEqual(r["mm/y"], 8.76e4 * 0.1 / (10 * 720 * 7.87), places=12)
        self.assertAlmostEqual(r["mpy"] / r["mm/y"], 1 / 0.0254, delta=0.02)        # K values agree with 1 mil = 0.0254 mm
        self.assertAlmostEqual(r["um/y"] / r["mm/y"], 1000, places=9)
        self.assertAlmostEqual(r["g/(m2·d)"], 24 * r["g/(m2·h)"], places=12)
        self.assertAlmostEqual(r["g/(m2·h)"], 1e4 * 0.1 / (10 * 720), places=12)   # D cancels for mass-flux units
        self.assertNotIn("mm/y", C.mass_loss_rate(0.1, 10.0, 720.0)["rates"])      # thickness units need D
        with self.assertRaises(C.CorrosionError):
            C.mass_loss_rate(0.1, 0, 720)

    def test_cleaning_cycles_point_b(self):
        n = [1, 2, 3, 4, 5, 6, 7, 8]
        W = [0.03, 0.06, 0.09, 0.092, 0.094, 0.096, 0.098, 0.100]
        r = C.cleaning_cycles(n, W)
        self.assertAlmostEqual(r["n_B"], 3.0, places=9)
        self.assertAlmostEqual(r["W_B"], 0.09, places=9)
        self.assertAlmostEqual(r["BC"]["b"], 0.002, places=9)
        with self.assertRaises(C.CorrosionError):
            C.cleaning_cycles([1, 2, 3], [0.1, 0.2, 0.3])

    def test_replicates(self):
        r = C.replicates([0.10, 0.12, 0.11])
        self.assertEqual(r["n"], 3)
        self.assertAlmostEqual(r["mean"], 0.11, places=12)
        self.assertAlmostEqual(r["s"], 0.01, places=12)
        self.assertIsNone(C.replicates([0.1])["s"])


class CathodicProtectionTest(unittest.TestCase):
    def test_coated_structure(self):
        r = C.cp_design(1000.0, 25.0, "0-30", "temperate", "II", "al_sw", "long_standoff")
        self.assertAlmostEqual(r["f_c"]["fcm"], 0.05 + 0.025 * 12.5, places=12)
        self.assertAlmostEqual(r["f_c"]["fcf"], 0.05 + 0.025 * 25, places=12)
        self.assertAlmostEqual(r["I_cm"], 1000 * 0.100 * 0.3625, places=9)
        self.assertAlmostEqual(r["M_a"], 36.25 * 25 * 8760 / (0.90 * 2000), places=6)

    def test_bare_steel_and_breakdown_cap(self):
        r = C.cp_design(10.0, 20.0, ">300", "arctic")
        self.assertEqual(r["f_c"]["fcm"], 1.0)
        self.assertAlmostEqual(r["I_ci"], 10 * 0.220, places=12)
        self.assertEqual(C.coating_factors("I", 25.0)["fcf"], 1.0)
        self.assertAlmostEqual(C.coating_factors("III", 20.0, "30-100")["fcm"], 0.02 + 0.008 * 10, places=12)
        with self.assertRaises(C.CorrosionError):
            C.cp_design(10.0, 20.0, "0-30", "polar")

    def test_tables_are_ordered(self):
        for band in C.CP_CURRENT.values():
            for ii, if_, im in band.values():
                self.assertTrue(ii >= if_ > im > 0)


class RechnerTest(unittest.TestCase):
    def call(self, name, *a):
        return E.STRFUNCS[name][0](None, *a)

    def test_functions(self):
        self.assertAlmostEqual(self.call("CRml", "mm/y", 1e-4, 1e-3, 720 * 3600.0, 7870.0),
                               8.76e4 * 0.1 / (10 * 720 * 7.87), places=9)
        self.assertAlmostEqual(self.call("CRml", "mm/a", 1e-4, 1e-3, 720 * 3600.0, 7870.0),
                               self.call("CRml", "mm/y", 1e-4, 1e-3, 720 * 3600.0, 7870.0), places=12)
        self.assertAlmostEqual(self.call("icp", "temperate", "0-30", "mean"), 0.100, places=12)
        self.assertAlmostEqual(self.call("Mcp", "al_sw", 36.25, 25 * 8760 * 3600.0, 0.9), 36.25 * 25 * 8760 / (0.9 * 2000), places=6)
        self.assertEqual(C.cite_sources('m = Mcp("zn_sw", I, t) + CRml("mpy", W, A, t, rho)'), ["astmg1", "dnvrpb401"])

    def test_sources_known(self):
        self.assertTrue(set(C.REFS_G1 + C.REFS_CP) <= set(S.REFS))


if __name__ == "__main__":
    unittest.main()
