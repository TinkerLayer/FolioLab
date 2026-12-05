"""Batteries and plating on paper (EC-8): Faraday capacities, energy, load voltage, Peukert, plating."""
import json
import unittest
from pathlib import Path

from labcalc import battery as B
from labcalc import chem
from labcalc import expr as E
from labcalc import potentials as P
from labcalc import sources as S


class CapacityTest(unittest.TestCase):
    def test_lifepo4_and_graphite(self):
        """Textbook values: LiFePO₄ ≈ 170 mAh/g, LiC₆ per C₆ host ≈ 372 mAh/g (n = 1)."""
        self.assertAlmostEqual(B.specific_capacity("LiFePO4", 1)["mAh_g"], 169.9, delta=0.1)
        self.assertAlmostEqual(B.specific_capacity("C6", 1)["mAh_g"], 371.9, delta=0.3)
        q = B.specific_capacity(72.06, 1)
        self.assertAlmostEqual(q["C_per_kg"], chem.FARADAY / 72.06 * 1000, places=6)

    def test_reaction_capacity_daniell(self):
        """Zn + CuSO₄ → ZnSO₄ + Cu, n = 2, over the mass of Zn and CuSO₄."""
        r = B.reaction_capacity([("Zn", 1), ("CuSO4", 1)], 2)
        m = chem.molar_mass("Zn")["M"] + chem.molar_mass("CuSO4")["M"]
        self.assertAlmostEqual(r["mAh_g"], 2 * chem.FARADAY / m / 3.6, places=9)
        w = B.specific_energy(B.ocv("Cu2+/Cu", "Zn2+/Zn")["E"], r["mAh_g"])
        self.assertAlmostEqual(w["Wh_kg"], 1.1 * r["mAh_g"], delta=0.01 * r["mAh_g"])
        self.assertAlmostEqual(w["J_per_kg"], w["Wh_kg"] * 3600, places=6)
        with self.assertRaises(B.BatteryError):
            B.reaction_capacity([], 2)
        with self.assertRaises(B.BatteryError):
            B.specific_capacity("Xq", 1)


class LoadPeukertPlatingTest(unittest.TestCase):
    def test_load_voltage(self):
        r = B.load_voltage(3.7, 2.0, 0.05)
        self.assertAlmostEqual(r["U"], 3.6, places=12)
        self.assertAlmostEqual(r["P_loss"], 0.2, places=12)
        with self.assertRaises(B.BatteryError):
            B.load_voltage(3.7, 1, -0.1)

    def test_peukert(self):
        """k = 1 gives C/I; k > 1 shortens the run time above the rated current."""
        self.assertAlmostEqual(B.peukert(100, 5, 1.0, 20)["t"], 20.0, places=12)
        r = B.peukert(100, 10, 1.2, 20)
        self.assertAlmostEqual(r["t"], 20 * (100 / 200) ** 1.2, places=12)
        self.assertLess(r["C_eff"], 100)

    def test_plating_nickel(self):
        """Ni²⁺ + 2 e⁻: 1 A for 1 h on 1 dm² at ρ = 8908 kg/m³ gives about 12.3 µm."""
        r = B.plating("Ni", 2, 1.0, 3600, 8908, 0.01)
        m = chem.molar_mass("Ni")["M"] / 1000 * 3600 / (2 * chem.FARADAY)
        self.assertAlmostEqual(r["m"], m, places=12)
        self.assertAlmostEqual(r["d"] * 1e6, 12.3, delta=0.1)
        back = B.plating("Ni", 2, 1.0, None, 8908, 0.01, d_target=r["d"])
        self.assertAlmostEqual(back["t_for_d"], 3600, places=6)
        with self.assertRaises(B.BatteryError):
            B.plating("Ni", 2, 1.0, 3600, 8908, 0.01, eta=1.5)


class RechnerTest(unittest.TestCase):
    def ev(self, src):
        return float(E.evaluate(E.parse(src), E.Ctx()))

    def test_functions(self):
        self.assertAlmostEqual(self.ev('Qsp("LiFePO4", 1)'), B.specific_capacity("LiFePO4", 1)["C_per_kg"], places=6)
        self.assertAlmostEqual(self.ev('dplate("Ni", 2, 1, 3600, 8908, 0.01)'), B.plating("Ni", 2, 1, 3600, 8908, 0.01)["d"], places=12)
        self.assertAlmostEqual(self.ev('tplate("Ni", 2, 1, 1.2e-5, 8908, 0.01, 0.95)'),
                               B.plating("Ni", 2, 1, None, 8908, 0.01, 0.95, d_target=1.2e-5)["t_for_d"], places=6)

    def test_citations_resolve(self):
        checks = json.loads((Path(P.__file__).with_name("data") / "source_checks.json").read_text("utf-8"))["checks"]
        for k in B.cite_sources('a = dplate("Ni", 2, 1, 1, 1, 1)') + B.REFS_PEUKERT:
            self.assertIn(k, S.REFS)
            self.assertIn(k, checks)


if __name__ == "__main__":
    unittest.main()
