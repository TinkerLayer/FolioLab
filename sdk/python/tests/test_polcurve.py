"""Fuel-cell and electrolyser polarisation curves (labcalc.polcurve, EC-10). Synthetic curves from the model equations;
water voltages from the CODATA key values (Cox et al. 1989): Δ_fH°(H2O, l) = −285.83 kJ/mol, S° 69.95 / 130.68 /
205.152 J/(mol·K) for H2O(l) / H2 / O2."""
import json
import math
import unittest
from pathlib import Path

import numpy as np

from labcalc import chem
from labcalc import polcurve as P
from labcalc import sources as S

F = chem.FARADAY


class Water(unittest.TestCase):
    def test_reversible_and_thermoneutral_voltage(self):
        w = P.water_voltages()
        dS = 69.95 - 130.68 - 0.5 * 205.152
        self.assertAlmostEqual(w["E_tn"], 285830 / (2 * F), places=9)                 # 1.4812 V
        self.assertAlmostEqual(w["E_rev"], (285830 + 298.15 * dS) / (2 * F), places=9)  # 1.2289 V
        self.assertAlmostEqual(w["E_rev"], 1.229, delta=5e-4)
        self.assertAlmostEqual(P.water_voltages(353.15)["E_rev"], (285830 + 353.15 * dS) / (2 * F), places=9)
        with self.assertRaises(P.PolCurveError):
            P.water_voltages(400)


class FuelCell(unittest.TestCase):
    i = np.linspace(0.005, 1.4, 60)

    def model(self, E0=0.98, b=0.06, R=0.18, m=2e-4, n=5.5):
        return E0 - b * np.log10(self.i) - R * self.i - m * np.exp(n * self.i)

    def test_recovers_all_five_parameters(self):
        f = P.fit_fuelcell(self.i, self.model())
        for k, v in (("E0", 0.98), ("b", 0.06), ("R", 0.18), ("m", 2e-4), ("n", 5.5)):
            self.assertAlmostEqual(f[k] / v, 1, places=6, msg=k)
        self.assertEqual(f["n_params"], 5)

    def test_noise_and_no_mass_transport(self):
        rng = np.random.default_rng(1)
        f = P.fit_fuelcell(self.i, self.model() + rng.normal(0, 0.002, len(self.i)))
        self.assertAlmostEqual(f["b"], 0.06, delta=0.005)
        self.assertAlmostEqual(f["R"], 0.18, delta=0.01)
        self.assertLess(f["rmse"], 0.0025)
        g = P.fit_fuelcell(self.i, self.model(m=0))
        self.assertEqual((g["m"], g["n"], g["n_params"]), (0.0, None, 3))
        self.assertAlmostEqual(g["R"], 0.18, places=9)

    def test_power_and_exchange_current(self):
        U = self.model()
        p = P.power(self.i, U)
        k = int(np.argmax(U * self.i))
        self.assertAlmostEqual(p["P_max"], U[k] * self.i[k], places=12)
        f = P.fit_fuelcell(self.i, U)
        E = P.water_voltages()["E_rev"]
        self.assertAlmostEqual(math.log10(P.exchange_current(f, E)), (0.98 - E) / 0.06, places=5)
        self.assertAlmostEqual(P.at_current(self.i, U, 0.5), float(np.interp(0.5, self.i, U)), places=12)
        self.assertIsNone(P.at_current(self.i, U, 2.0))

    def test_refusals(self):
        with self.assertRaises(P.PolCurveError):
            P.fit_fuelcell([0.1, 0.2, 0.3], [0.8, 0.7, 0.6])
        with self.assertRaises(P.PolCurveError):
            P.fit_electrolyser([0.1, 0.2, 0.3, 0.4, 0.5], [2.0, 1.9, 1.8, 1.7, 1.6])     # falling: no electrolyser


class Electrolyser(unittest.TestCase):
    def test_recovers_parameters_and_i0(self):
        i = np.linspace(0.02, 2.0, 30)
        e = P.fit_electrolyser(i, 1.40 + 0.05 * np.log10(i) + 0.15 * i)
        self.assertAlmostEqual(e["E0"], 1.40, places=9)
        self.assertAlmostEqual(e["b"], 0.05, places=9)
        self.assertAlmostEqual(e["R"], 0.15, places=9)
        E = P.water_voltages()["E_rev"]
        self.assertAlmostEqual(math.log10(P.exchange_current(e, E)), (E - 1.40) / 0.05, places=6)

    def test_sources_known(self):
        self.assertTrue(set(P.REFS + P.REFS_THERMO) <= set(S.REFS))
        checks = json.loads((Path(P.__file__).with_name("data") / "source_checks.json").read_text("utf-8"))["checks"]
        for k in P.REFS + P.REFS_THERMO:
            self.assertIn(k, checks, f"{k} has no entry in source_checks.json")


if __name__ == "__main__":
    unittest.main()
