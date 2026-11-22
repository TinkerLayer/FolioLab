"""Hilfe beim Anlegen: jeder Zusammenhang gegen einen von Hand gerechneten Wert."""
import datetime as dt
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import labassist as A                         # noqa: E402
from labcalc import uncertainty as UN         # noqa: E402


class Material(unittest.TestCase):
    def test_two_elastic_constants_give_the_others(self):
        r = A.assist("material", {"E": 210, "nu": 0.3})
        self.assertAlmostEqual(r["derived"]["G"]["v"], 210 / 2.6, places=9)
        self.assertAlmostEqual(r["derived"]["K"]["v"], 175, places=9)
        self.assertEqual(r["derived"]["G"]["ref"]["key"], "gross2")

    def test_every_pair_closes(self):
        E, nu = 200.0, 0.25
        G, K = E / (2 * (1 + nu)), E / (3 * (1 - 2 * nu))
        all_v = {"E": E, "G": G, "K": K, "nu": nu}
        for a, b in (("E", "G"), ("E", "K"), ("E", "nu"), ("G", "K"), ("G", "nu"), ("K", "nu")):
            r = A.assist("material", {a: all_v[a], b: all_v[b]})
            for k in all_v:
                if k not in (a, b):
                    self.assertAlmostEqual(r["derived"][k]["v"], all_v[k], places=8, msg=f"{a},{b} -> {k}")

    def test_entered_value_is_never_overwritten(self):
        r = A.assist("material", {"E": 210, "nu": 0.3, "G": 95})
        self.assertNotIn("G", r["derived"])
        self.assertEqual(r["entered"]["G"], 95)
        self.assertEqual(len(r["conflicts"]), 1, "ein Widerspruch wird einmal gemeldet")

    def test_rounded_values_are_no_conflict(self):
        self.assertEqual(A.assist("material", {"E": 210, "nu": 0.3, "G": 81})["conflicts"], [])

    def test_units_are_converted(self):
        r = A.assist("material", {"E": {"v": 210000, "u": "MPa"}, "nu": 0.3})
        self.assertAlmostEqual(r["entered"]["E"], 210, places=9)
        self.assertIn("E", A.assist("material", {"E": {"v": 1, "u": "kg"}})["errors"])

    def test_derived_indices(self):
        r = A.assist("material", {"E": 70, "rho": 2.7, "Rm": 300, "Rp": 250, "A": 10, "lambda": 237, "cp": 900})
        d = r["derived"]
        self.assertAlmostEqual(d["E_rho"]["v"], 70 / 2.7)
        self.assertAlmostEqual(d["Rp_Rm"]["v"], 250 / 300)
        self.assertAlmostEqual(d["eps_f"]["v"], math.log(1.1))
        self.assertAlmostEqual(d["a_th"]["v"], 237 / (2700 * 900) * 1e6, places=6)

    def test_no_empirical_conversion(self):
        self.assertNotIn("Rm", A.assist("material", {"HV": 200})["derived"])

    def test_decimal_comma_and_bad_number(self):
        self.assertEqual(A.assist("material", {"nu": "0,3"})["entered"]["nu"], 0.3)
        self.assertIn("E", A.assist("material", {"E": "abc"})["errors"])


class Substance(unittest.TestCase):
    def test_formula_gives_molar_mass_and_composition(self):
        r = A.assist("substance", {}, {"formula": "H2O"})
        self.assertAlmostEqual(r["derived"]["M"]["v"], 18.015, places=2)
        self.assertAlmostEqual(sum(x["frac"] for x in r["composition"]), 1.0)

    def test_entered_mass_is_checked_against_the_formula(self):
        r = A.assist("substance", {"M": 20}, {"formula": "H2O"})
        self.assertEqual(r["entered"]["M"], 20)
        self.assertGreater(r["M_check"]["dev_pct"], 5)

    def test_bad_formula_is_reported(self):
        self.assertIn("formula", A.assist("substance", {}, {"formula": "Xx9"})["errors"])

    def test_molar_volume(self):
        r = A.assist("substance", {"density": 0.789}, {"formula": "C2H6O"})
        self.assertAlmostEqual(r["derived"]["Vm"]["v"], r["derived"]["M"]["v"] / 0.789)

    def test_acid_constants(self):
        r = A.assist("substance", {"pka": 4.76})
        self.assertAlmostEqual(r["derived"]["Ka"]["v"], 10 ** -4.76)
        self.assertAlmostEqual(r["derived"]["pkb"]["v"], 13.995 - 4.76, places=2)
        self.assertAlmostEqual(A.assist("substance", {"Ka": 1e-5})["derived"]["pka"]["v"], 5.0)

    def test_antoine_boiling_point(self):
        # Wasser, 60–150 °C: A 8,14019, B 1810,94, C 244,485 (mmHg, °C) ergibt rund 100 °C
        r = A.assist("substance", {"ant_A": 8.14019, "ant_B": 1810.94, "ant_C": 244.485})
        self.assertAlmostEqual(r["derived"]["bp"]["v"], 100.0, delta=0.2)


class Device(unittest.TestCase):
    def test_contributions(self):
        r = A.assist("device", {"res": 0.01, "mpe": 0.02, "U_cal": 0.03, "k_cal": 2})
        d = r["derived"]
        self.assertAlmostEqual(d["u_res"]["v"], 0.01 / (2 * math.sqrt(3)))
        self.assertAlmostEqual(d["u_mpe"]["v"], 0.02 / math.sqrt(3))
        self.assertAlmostEqual(d["u_cal"]["v"], 0.015)
        self.assertAlmostEqual(d["u_c"]["v"], math.sqrt(d["u_res"]["v"] ** 2 + d["u_mpe"]["v"] ** 2 + 0.015 ** 2))

    def test_certificate_without_k_is_named(self):
        self.assertTrue(A.assist("device", {"U_cal": 0.03})["notes"])

    def test_calibration_due(self):
        c = A.calibration_due("2026-01-31", 1, dt.date(2026, 3, 1))
        self.assertEqual(c["due"], "2026-02-28")
        self.assertTrue(c["expired"])
        self.assertFalse(A.calibration_due("2026-12-01", 12, dt.date(2026, 12, 2))["expired"])
        self.assertEqual(A.calibration_due("2026-11-15", 2, dt.date(2026, 11, 20))["due"], "2027-01-15")
        self.assertIn("error", A.calibration_due("gestern", 12))

    def test_parts_match_the_uncertainty_module(self):
        parts = A.device_parts({"res": 0.01, "mpe": 0.02, "rel_pct": 0.5, "U_cal": 0.03, "k_cal": 2})
        UN.set_own_instruments([{"id": "t", "name": "t", "unit": "N", "parts": parts, "group": "own"}])
        try:
            got = UN.instrument_parts("t", 100.0, "N")
        finally:
            UN.set_own_instruments([])
        self.assertAlmostEqual(got[0]["u"], 0.01 / (2 * math.sqrt(3)))
        self.assertAlmostEqual(got[1]["u"], 0.02 / math.sqrt(3))
        self.assertAlmostEqual(got[2]["u"], 0.5 / math.sqrt(3))
        self.assertAlmostEqual(got[3]["u"], 0.015)


class Crystal(unittest.TestCase):
    def test_cubic_iron(self):
        r = A.assist("phase", {"a": 0.28665, "Z": 2, "M": 55.845}, {"system": "cubic"})
        self.assertAlmostEqual(r["derived"]["V"]["v"], 0.28665 ** 3, places=9)
        self.assertAlmostEqual(r["derived"]["rho_x"]["v"], 7.875, delta=0.01)

    def test_hexagonal_volume(self):
        r = A.assist("phase", {"a": 0.32, "c": 0.52}, {"system": "hexagonal"})
        self.assertAlmostEqual(r["derived"]["V"]["v"], 0.32 ** 2 * 0.52 * math.sqrt(3) / 2, places=9)

    def test_contradiction_with_the_system(self):
        self.assertIn("gamma", A.assist("phase", {"a": 0.3, "gamma": 100}, {"system": "cubic"})["errors"])


class Other(unittest.TestCase):
    def test_band(self):
        self.assertAlmostEqual(A.assist("irband", {"nu": 1000})["derived"]["lam"]["v"], 10.0)
        r = A.assist("irband", {"low": 1650, "high": 1750})
        self.assertEqual(r["derived"]["nu"]["v"], 1700)
        self.assertEqual(r["derived"]["width"]["v"], 100)

    def test_specimen(self):
        r = A.assist("specimen", {"d0": 10})
        self.assertAlmostEqual(r["derived"]["S0"]["v"], 25 * math.pi)
        self.assertAlmostEqual(r["derived"]["L0_prop"]["v"], 5.65 * math.sqrt(25 * math.pi))
        self.assertAlmostEqual(A.assist("specimen", {"a0": 2, "b0": 20})["derived"]["S0"]["v"], 40)

    def test_constant(self):
        self.assertAlmostEqual(A.assist("constant", {"value": 2.0, "u": 0.01})["derived"]["ur"]["v"], 0.005)

    def test_equation(self):
        c = A.check_equation("F = m*a")
        self.assertTrue(c["ok"])
        self.assertEqual(c["sym"], "F")
        self.assertEqual(c["names"], ["a", "m"])
        self.assertFalse(A.check_equation("m*(a").get("ok"))
        self.assertFalse(A.check_equation("").get("ok"))


if __name__ == "__main__":
    unittest.main()
