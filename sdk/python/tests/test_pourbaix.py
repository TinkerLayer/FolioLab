"""Pourbaix diagrams (EC-7): lines against the analytic Nernst form and against Pourbaix's atlas (Cu, Zn)."""
import math
import unittest

from labcalc import pourbaix as PB
from labcalc import sources

S = 8.314462618 * 298.15 * math.log(10) / 96485.33212


class LinesTest(unittest.TestCase):
    def test_atlas_lines_cu_zn(self):
        # Pourbaix 1974: Cu²⁺/Cu E° 0.337 → 0.160 V at 10⁻⁶; Cu₂O/Cu 0.471 − 0.0591 pH; CuO/Cu₂O 0.669 − 0.0591 pH;
        # Zn²⁺/Zn −0.763 → −0.940 V at 10⁻⁶; ZnO/Zn −0.439 − 0.0591 pH (all within 0.03 V; the differences are
        # the newer ΔfG° values)
        cases = [("Cu", "Cu^2+", "Cu", 0.160, 0.0), ("Cu", "Cu2O", "Cu", 0.471, -S), ("Cu", "CuO", "Cu2O", 0.669, -S),
                 ("Zn", "Zn^2+", "Zn", -0.940, 0.0), ("Zn", "ZnO", "Zn", -0.439, -S)]
        for m, a, b, E0, slope in cases:
            r = PB.boundary(m, a, b)
            self.assertFalse(r["vertical"])
            self.assertAlmostEqual(r["E0"], E0, delta=0.03, msg=f"{a}/{b}")
            self.assertAlmostEqual(r["slope"], slope, places=6)

    def test_nernst_activity_shift(self):
        # one decade of a(Me²⁺) moves a 2-electron line by s/2
        e6 = PB.boundary("Cu", "Cu^2+", "Cu", a=1e-6)["E0"]
        e0 = PB.boundary("Cu", "Cu^2+", "Cu", a=1.0)["E0"]
        self.assertAlmostEqual(e0 - e6, 6 * S / 2, places=6)
        self.assertAlmostEqual(e0, 0.339, delta=0.005)   # E°(Cu²⁺/Cu) from ΔfG° 65.0 kJ/mol

    def test_acid_base_line_vertical(self):
        r = PB.boundary("Zn", "Zn^2+", "ZnO")
        self.assertTrue(r["vertical"])
        self.assertTrue(7 < r["pH"] < 10)

    def test_water_lines(self):
        d = PB.diagram("Fe")
        self.assertAlmostEqual(d["water"]["H2"][1], -S, places=9)
        self.assertAlmostEqual(d["water"]["O2"][0], 1.229, delta=0.001)


class DiagramTest(unittest.TestCase):
    def test_regions_cover_window(self):
        for m in PB.SYSTEMS:
            d = PB.diagram(m, pH=(-2, 16), E=(-2, 2.2))
            total = sum(PB._area(r["poly"]) for r in d["regions"])
            self.assertAlmostEqual(total, 18 * 4.2, delta=1e-6, msg=m)
            kinds = {r["kind"] for r in d["regions"]}
            self.assertEqual(kinds, {"metal", "aq", "solid"}, m)

    def test_region_labels_agree_with_stable(self):
        for m in PB.SYSTEMS:
            for r in PB.diagram(m)["regions"]:
                x, y = r["label_at"]
                self.assertEqual(PB.stable(m, y, x)["f"], r["f"], f"{m} {r['f']}")

    def test_label_box_inside_field(self):
        d = PB.diagram("Fe")
        by = {r["f"]: r for r in d["regions"]}
        self.assertFalse(by["Fe"]["small"])
        for r in d["regions"]:
            if not r["small"]:
                x, y = r["label_at"]
                self.assertTrue(PB._inside(r["poly"], x, y))
        self.assertIsNone(PB._label_point([[0, 0], [18, 0], [18, 0.05]], 5, (-2, 16), (-2, 2.2)))

    def test_readings(self):
        self.assertEqual(PB.stable("Fe", -0.8, 7)["region"], "immunity")
        self.assertEqual(PB.stable("Fe", -0.2, 3)["region"], "corrosion")
        self.assertEqual(PB.stable("Fe", 0.3, 9)["region"], "passivation")
        self.assertEqual(PB.stable("Fe", 0.3, 9)["f"], "Fe2O3")
        self.assertEqual(PB.stable("Al", -0.5, 6)["region"], "passivation")
        self.assertEqual(PB.stable("Al", -0.5, 12)["region"], "corrosion")
        self.assertEqual(PB.stable("Cu", 0.0, 7)["region"], "immunity")
        self.assertTrue(PB.stable("Cu", 0.5, 5)["in_water"])
        self.assertFalse(PB.stable("Cu", 1.5, 5)["in_water"])

    def test_pretty(self):
        self.assertEqual(PB.pretty("Fe2O3"), "Fe₂O₃")
        self.assertEqual(PB.pretty("Fe^2+"), "Fe²⁺")
        self.assertEqual(PB.pretty("HFeO2^-"), "HFeO₂⁻")
        self.assertEqual(PB.pretty("Ni(OH)2"), "Ni(OH)₂")

    def test_errors(self):
        with self.assertRaises(PB.PourbaixError):
            PB.diagram("Xx")
        with self.assertRaises(PB.PourbaixError):
            PB.species("Fe", a=0)
        with self.assertRaises(PB.PourbaixError):
            PB.boundary("Fe", "Fe^2+", "CuO")

    def test_refs_known(self):
        for k in PB.REFS:
            self.assertIn(k, sources.REFS)


if __name__ == "__main__":
    unittest.main()
