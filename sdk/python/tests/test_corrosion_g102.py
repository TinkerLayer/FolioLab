"""IN-5: one corrosion rate from i_corr for the whole suite. labcalc.corrosion.g102_rate (ASTM G102) is what Werkstoffe
uses, and it agrees with Faraday's law, which is Rechner's equation wk_corr_rate (v = i·M/(z·F·ρ))."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "sdk" / "python"))

from labcalc import corrosion as CO  # noqa: E402

F = 96485.33212                                     # C/mol
YEAR_S = 365.25 * 24 * 3600


def faraday_mm_a(i_uA_cm2, M, z, rho):
    """v = i·M/(z·F·ρ) with i in A/cm², M in g/mol, ρ in g/cm³ → cm/s → mm/a."""
    return i_uA_cm2 * 1e-6 * M / (z * F * rho) * YEAR_S * 10


class G102(unittest.TestCase):
    def test_iron_known_answer(self):
        ew = CO.equivalent_weight("Fe")
        r = CO.g102_rate(10.0, ew["EW"], ew["rho"])
        self.assertAlmostEqual(r["mm_a"], 3.27e-3 * 10 * ew["EW"] / ew["rho"], places=12)
        self.assertAlmostEqual(r["mm_a"], 0.116, delta=0.002)       # 1 µA/cm² ≈ 11.6 µm/a for iron (G102 table)

    def test_agrees_with_faraday_as_in_rechner(self):
        for el in ("Fe", "Zn", "Al", "Cu", "Ni"):
            ew = CO.equivalent_weight(el)
            if not ew["rho"]:
                continue
            g = CO.g102_rate(5.0, ew["EW"], ew["rho"])["mm_a"]
            f = faraday_mm_a(5.0, ew["M"], ew["n"], ew["rho"])
            self.assertAlmostEqual(g / f, 1.0, delta=0.002, msg=el)      # K₁ is printed to three digits

    def test_rechner_equation_is_faraday(self):
        lib = (ROOT / "modules" / "rechner" / "rechner" / "library.py").read_text(encoding="utf-8")
        self.assertIn('"v_corr = i_corr*M/(z_e*F_c*rho)"', lib)

    def test_werkstoffe_uses_the_sdk(self):
        sys.path.insert(0, str(ROOT / "modules" / "werkstoffe"))
        from werk import corrcreep as CC
        ew = CC.equivalent_weight("Zn")
        self.assertEqual(CC.corrosion_rate(3.0, ew["EW"], ew["rho"])["mm_a"], CO.g102_rate(3.0, ew["EW"], ew["rho"])["mm_a"])
        self.assertIs(CC.VALENCE, CO.VALENCE)

    def test_bad_input(self):
        with self.assertRaises(CO.CorrosionError):
            CO.g102_rate(1, 10, 0)
        with self.assertRaises(CO.CorrosionError):
            CO.equivalent_weight("Xx")


if __name__ == "__main__":
    unittest.main()
