"""Analytical electrochemistry (EC-9): conductometry and potentiometry against closed forms, synthetic data only."""
import json
import math
import unittest
from pathlib import Path

import numpy as np

from labcalc import conductometry as C
from labcalc import expr as E
from labcalc import potentiometry as P
from labcalc import sources as S

S25 = math.log(10) * 8.314462618 * 298.15 / 96485.33212


class ConductometryTest(unittest.TestCase):
    def test_lambda0_from_ions(self):
        self.assertAlmostEqual(C.lambda0("NaCl")["Lambda0"], 50.08 + 76.31, places=6)
        self.assertAlmostEqual(C.lambda0("CaCl2")["Lambda0"], 2 * 59.47 + 2 * 76.31, places=6)
        self.assertAlmostEqual(C.lambda0("Ca2+, Cl-")["Lambda0"], C.lambda0("CaCl2")["Lambda0"], places=9)
        self.assertAlmostEqual(C.lambda0("CH3COOH")["Lambda0"], 349.65 + 40.9, places=6)
        self.assertAlmostEqual(C.lambda0("Na2SO4")["Lambda0"], 2 * 50.08 + 2 * 80.0, places=6)
        with self.assertRaises(C.ConductometryError):
            C.lambda0("XeF6")

    def test_cell_constant_and_molar(self):
        k = C.kcl_standard(0.01)["kappa"]
        cc = C.cell_constant(k / 0.85, k)
        self.assertAlmostEqual(cc["K_cell"], 0.85, places=12)
        self.assertAlmostEqual(C.kappa(1e-3, 0.85), 0.85e-3, places=15)
        self.assertAlmostEqual(C.molar_conductivity(1.2639e-3, 0.01), 126.39, places=6)

    def test_kohlrausch(self):
        c = np.array([1e-4, 5e-4, 1e-3, 5e-3, 1e-2])
        r = C.kohlrausch(c, 126.39 - 89.0 * np.sqrt(c))
        self.assertAlmostEqual(r["Lambda0"], 126.39, places=6)
        self.assertAlmostEqual(r["K"], 89.0, places=6)

    def test_ostwald_recovers_ka(self):
        Ka, L0 = 1.75e-5, 390.55
        c = np.array([1e-4, 5e-4, 1e-3, 5e-3, 1e-2, 5e-2])
        a = (-Ka + np.sqrt(Ka * Ka + 4 * Ka * c)) / (2 * c)
        r = C.ostwald(c, a * L0)
        self.assertAlmostEqual(r["Ka"] / Ka, 1.0, places=6)
        self.assertAlmostEqual(r["Lambda0"], L0, places=4)
        r2 = C.ostwald(c, a * L0, L0)
        self.assertAlmostEqual(r2["Ka"] / Ka, 1.0, places=9)
        self.assertAlmostEqual(r2["pKa"], -math.log10(Ka), places=9)

    def test_endpoint_two_branches(self):
        V = np.arange(0, 20.5, 1.0)
        k = np.where(V < 10, 4.0 - 0.3 * V, 1.0 + 0.12 * (V - 10))
        r = C.endpoint(V, k)
        self.assertAlmostEqual(r["V_eq"], 10.0, places=6)
        self.assertAlmostEqual(r["kappa_eq"], 1.0, places=6)
        # with dilution correction the corrected data of a diluted V-shape give the same end point
        V0 = 50.0
        r2 = C.endpoint(V, k * V0 / (V0 + V), V0=V0)
        self.assertAlmostEqual(r2["V_eq"], 10.0, places=6)


class PotentiometryTest(unittest.TestCase):
    def test_slope_and_calibration(self):
        self.assertAlmostEqual(P.nernst_slope(1) * 1000, 59.16, delta=0.01)
        self.assertAlmostEqual(P.nernst_slope(-2), -S25 / 2, places=9)
        a = np.array([1e-5, 1e-4, 1e-3, 1e-2])
        r = P.calibration(a, 0.120 + 0.0285 * np.log10(a), z=2)
        self.assertAlmostEqual(r["S_mV"], 28.5, places=6)
        self.assertAlmostEqual(r["percent"], 100 * 0.0285 / (S25 / 2), places=6)
        self.assertAlmostEqual(P.concentration(0.120 + 0.0285 * -3.5, 0.120, 0.0285), 10 ** -3.5, places=12)

    def test_standard_addition(self):
        S, cx, Vx, Vs, cs, E0 = 0.0592, 2.0e-4, 50.0, 0.5, 0.1, 0.2
        E1 = E0 + S * math.log10(cx)
        E2 = E0 + S * math.log10((cx * Vx + cs * Vs) / (Vx + Vs))
        self.assertAlmostEqual(P.standard_addition(E1, E2, S, Vx, Vs, cs)["c_x"], cx, places=12)

    def test_gran_addition(self):
        S, cx, V0, cs, E0 = 0.0592, 3.0e-4, 50.0, 0.01, 0.15
        V = np.array([0.5, 1.0, 1.5, 2.0, 2.5])
        E_ = E0 + S * np.log10((cx * V0 + cs * V) / (V0 + V))
        r = P.gran_addition(V, E_, S, V0, cs)
        self.assertAlmostEqual(r["c_x"] / cx, 1.0, places=9)

    def test_gran_titration(self):
        # Cl⁻ (50 mL, 0.01 M) with 0.1 M Ag⁺, chloride electrode (S < 0): before V_eq = 5 mL
        S, V0, c0, ct = -0.0592, 50.0, 0.01, 0.1
        V = np.array([1.0, 2.0, 3.0, 4.0])
        cl = (c0 * V0 - ct * V) / (V0 + V)
        r = P.gran_titration(V, 0.2 + S * np.log10(cl), S, V0)
        self.assertAlmostEqual(r["V_eq"], 5.0, places=9)

    def test_redox_titration_fe_ce(self):
        r = P.redox_titration("Fe3+/Fe2+", 0.1, 25.0, "Ce4+/Ce3+", 0.1, 50.0, n=400)
        self.assertAlmostEqual(r["V_eq"], 25.0, places=12)
        self.assertAlmostEqual(r["E_eq"], (0.771 + 1.72) / 2, places=6)
        V, Ev = np.array(r["V"]), np.array(r["E"])
        # half-way: E = E°(Fe); at 2 V_eq: E = E°(Ce)
        self.assertAlmostEqual(float(np.interp(12.5, V, Ev)), 0.771, delta=0.002)
        self.assertAlmostEqual(float(np.interp(50.0, V, Ev)), 1.72, delta=0.002)
        self.assertAlmostEqual(float(np.interp(25.0, V, Ev)), r["E_eq"], delta=0.01)
        ip = P.inflection(V, Ev)
        self.assertAlmostEqual(ip["V_eq"], 25.0, delta=0.15)
        with self.assertRaises(P.PotentiometryError):
            P.redox_titration("Ce4+/Ce3+", 0.1, 25, "Fe3+/Fe2+", 0.1, 50)

    def test_redox_titration_counts_particles(self):
        # 2 S₂O₃²⁻ per I₃⁻: 25 mL of 0.1 mol/L need 12.5 mL of 0.1 mol/L I₃⁻; 6 Fe²⁺ per Cr₂O₇²⁻
        r = P.redox_titration("S4O6^2-/S2O3^2-", 0.1, 25.0, "I3-/I-", 0.1, 30.0, n=300)
        self.assertAlmostEqual(r["V_eq"], 12.5, places=12)
        ip = P.inflection(np.array(r["V"]), np.array(r["E"]))
        self.assertAlmostEqual(ip["V_eq"], 12.5, delta=0.15)
        # half-way by hand: [S₂O₃²⁻] = 1.25 mmol/31.25 mL = 0.04, [S₄O₆²⁻] = 0.625/31.25 = 0.02 mol/L
        self.assertAlmostEqual(float(np.interp(6.25, r["V"], r["E"])), 0.024 - S25 / 2 * np.log10(0.04 ** 2 / 0.02), delta=2e-4)
        r = P.redox_titration("Fe3+/Fe2+", 0.1, 25.0, "Cr2O7^2-/Cr3+", 0.1, 10.0, pH=0)
        self.assertAlmostEqual(r["V_eq"], 25 / 6, places=12)

    def test_redox_unequal_n(self):
        # 5 Fe²⁺ per MnO₄⁻: E_eq = (1·E_a + 5·E_t)/6 with formal potentials (given as numbers)
        r = P.redox_titration((0.68, 1), 0.1, 25.0, (1.51, 5), 0.02, 50.0)
        self.assertAlmostEqual(r["V_eq"], 25.0, places=12)
        self.assertAlmostEqual(r["E_eq"], (0.68 + 5 * 1.51) / 6, places=12)


class RechnerAndSourcesTest(unittest.TestCase):
    def ev(self, src):
        return float(E.evaluate(E.parse(src), E.Ctx()))

    def test_functions(self):
        self.assertAlmostEqual(self.ev('L0("NaCl")'), 126.39e-4, places=10)
        self.assertAlmostEqual(self.ev('kKCl("0.01")'), 0.1413, places=10)
        self.assertAlmostEqual(self.ev('Snernst("Ca2+")'), S25 / 2, places=9)
        self.assertAlmostEqual(self.ev('Snernst("F-")'), -S25, places=9)

    def test_citations_resolve(self):
        checks = json.loads((Path(C.__file__).with_name("data") / "source_checks.json").read_text("utf-8"))["checks"]
        keys = (C.cite_sources('L0("NaCl") + kKCl("0.1")') + P.cite_sources('Snernst("Na+")') + P.REFS_GRAN + P.REFS_REDOX)
        self.assertTrue(keys)
        for k in keys:
            self.assertIn(k, S.REFS)
            self.assertIn(k, checks)


if __name__ == "__main__":
    unittest.main()
